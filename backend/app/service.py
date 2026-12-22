"""The analysis service: loads the saved model, runs jobs in a queue, reads results."""
import logging
import secrets
import shutil
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select

from . import config
from .database import Hit, Job, SessionLocal, User, now
from .detection import BlastEngine, ResistanceModel, blast_available, clean_hits
from .sequences import InputError, input_stats, parse_fasta, to_fasta

log = logging.getLogger("resistoscan")
ENGINE_ORDER = ("kmer", "blast")              # the k-mer model is the primary engine


class JobCancelled(Exception):
    pass


class AnalysisService:
    def __init__(self, model_dir: Path = config.MODEL_DIR):
        self.model_dir = Path(model_dir)
        self.lock = threading.Lock()
        self.cancelled: set[int] = set()
        self.pool = ThreadPoolExecutor(max_workers=config.WORKERS, thread_name_prefix="job")
        self._load(ResistanceModel.load(self.model_dir))

    # model ---------------------------------------------------------------
    def _load(self, model: ResistanceModel):
        engines = {"kmer": model.kmer_engine}
        if blast_available():
            try:
                engines["blast"] = BlastEngine(model.genes["sequence"].tolist(), config.CACHE,
                                               model.version, config.BLAST_THREADS)
            except RuntimeError as error:                  # BLAST is optional
                log.warning("BLAST disabled: %s", error)
        with self.lock:
            self.model, self.engines = model, engines
        log.info("Model CARD %s loaded: %s genes, engines %s", model.version,
                 model.meta["genes"], ", ".join(engines))

    def warm_up(self):
        """Compile the Smith-Waterman loop once so the first job is not slow."""
        gene = self.model.genes["sequence"].iloc[0]
        self.model.kmer_engine.detect({"warmup": "ACGT" * 50 + gene + "TTGCA" * 40}, 90, 80)

    def info(self) -> dict:
        meta = self.model.meta
        return {"card_version": meta["card_version"], "model_built": meta["built_at"],
                "genes": meta["genes"], "variant_genes": meta["variant_genes"],
                "mutations": meta["mutations"], "kmers": meta["kmers"], "k": meta["k"],
                "engines": [e for e in ENGINE_ORDER if e in self.engines],
                "disclaimer": config.DISCLAIMER, "credit": config.CARD_CREDIT,
                "max_mb": config.MAX_BYTES // 2**20,
                "samples": {key: value[0] for key, value in config.SAMPLES.items()}}

    def update_model(self, archive_bytes: bytes) -> str:
        """Admin: build a new model from an uploaded CARD archive, save it, swap it in."""
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "card.tar.bz2"
            archive.write_bytes(archive_bytes)
            model = ResistanceModel.build(archive, self.model.meta["k"])
            staging = self.model_dir.with_name(self.model_dir.name + "_new")
            shutil.rmtree(staging, ignore_errors=True)
            model.save(staging)
            backup = self.model_dir.with_name(self.model_dir.name + "_old")
            shutil.rmtree(backup, ignore_errors=True)
            self.model_dir.rename(backup)
            staging.rename(self.model_dir)
        self._load(model)
        return model.version

    # jobs ----------------------------------------------------------------
    def submit(self, text: str, file_name: str, engine: str, user_id: int | None,
               identity: float, coverage: float, include_weak: bool) -> Job:
        if engine == "both" and "blast" not in self.engines:
            engine = "kmer"
        if engine not in ("both", *self.engines):
            raise InputError(f"Engine must be one of: both, {', '.join(self.engines)}.")
        if not (70 <= identity <= 100 and 50 <= coverage <= 100):
            raise InputError("Identity must be 70-100 % and coverage 50-100 %.")
        records = parse_fasta(text)
        stats = input_stats(records)
        path = config.UPLOADS / f"{secrets.token_hex(16)}.fasta"   # random, safe name
        path.write_text(to_fasta(records))
        with SessionLocal() as db:
            job = Job(user_id=user_id, access_key=secrets.token_urlsafe(16),
                      file_name=Path(file_name).name[:200] or "input.fasta",
                      file_path=str(path), seq_length=stats["total_length"],
                      gc_content=stats["gc_content"],
                      contigs={n: len(s) for n, s in records.items()},
                      engine=engine, identity_min=identity, coverage_min=coverage,
                      include_weak=include_weak, card_version=self.model.version)
            db.add(job)
            db.commit()
        self.pool.submit(self.run, job.id)
        return job

    def _update(self, job_id: int, **values):
        with SessionLocal() as db:
            job = db.get(Job, job_id)
            if job:
                for column, value in values.items():
                    setattr(job, column, value)
                db.commit()

    def run(self, job_id: int):
        try:
            with SessionLocal() as db:
                job = db.get(Job, job_id)
            model, engines = self.model, self.engines

            def report(percent, step):
                if job_id in self.cancelled:
                    raise JobCancelled
                self._update(job_id, progress=int(percent), step=step)

            self._update(job_id, status="running", started_at=now())
            report(3, "reading input")
            records = parse_fasta(Path(job.file_path).read_text())
            identity, coverage = job.identity_min, job.coverage_min
            if job.include_weak:
                identity, coverage = min(identity, config.WEAK_IDENTITY), min(coverage, config.WEAK_COVERAGE)

            names = [e for e in ENGINE_ORDER if job.engine in (e, "both") and e in engines]
            rows, run_times = [], {}
            for number, name in enumerate(names):
                low, size = 5 + 80 * number / len(names), 80 / len(names)
                report(low, f"searching with {name}")
                begin = time.perf_counter()
                raw = engines[name].detect(records, identity, coverage,
                                           lambda part: report(low + size * part, f"aligning with {name}"))
                run_times[name] = round(time.perf_counter() - begin, 2)
                for hit in clean_hits(raw, job.identity_min, job.coverage_min):
                    gene = model.genes.iloc[hit.pop("gene_index")]
                    rows.append(Hit(job_id=job_id, engine=name, aro_id=gene["aro_id"],
                                    gene_name=gene["gene_name"], gene_family=gene["gene_family"],
                                    drug_class=gene["drug_class"], mechanism=gene["mechanism"],
                                    **hit))
            report(87, "checking point mutations")
            begin = time.perf_counter()
            mutations = model.find_mutations(records)
            run_times["mutations"] = round(time.perf_counter() - begin, 2)
            report(97, "saving results")
            with SessionLocal() as db:
                db.add_all(rows)
                db.commit()
            self._update(job_id, status="finished", progress=100, step="done",
                         run_times=run_times, mutations=mutations, finished_at=now())
        except JobCancelled:
            self._update(job_id, status="cancelled", step="cancelled", finished_at=now())
        except Exception as error:                         # one bad job never stops the others
            log.exception("job %s failed", job_id)
            self._update(job_id, status="failed", step="failed",
                         error=f"{type(error).__name__}: {error}"[:500], finished_at=now())
        finally:
            self.cancelled.discard(job_id)

    def cancel(self, job: Job):
        if job.status in ("queued", "running"):
            self.cancelled.add(job.id)

    def delete(self, job: Job):
        if job.status in ("queued", "running"):
            raise InputError("Cancel the analysis before deleting it.")
        Path(job.file_path).unlink(missing_ok=True)
        with SessionLocal() as db:
            db.delete(db.get(Job, job.id))
            db.commit()

    def recover(self):
        """After a restart, jobs that were running cannot continue: mark them failed."""
        with SessionLocal() as db:
            for job in db.scalars(select(Job).where(Job.status.in_(["queued", "running"]))):
                job.status, job.step, job.error = "failed", "failed", "Server restarted during the analysis."
            db.commit()

    def purge_guest_jobs(self, hours: int = config.GUEST_HOURS) -> int:
        with SessionLocal() as db:
            old = db.scalars(select(Job).where(
                Job.user_id.is_(None), Job.created_at < now() - timedelta(hours=hours),
                Job.status.not_in(["queued", "running"]))).all()
        for job in old:
            self.delete(job)
        return len(old)


# reading results ---------------------------------------------------------
def get_job(job_id: int) -> Job | None:
    with SessionLocal() as db:
        return db.get(Job, job_id)


def can_open(job: Job | None, user: User | None, key: str | None) -> bool:
    if job is None:
        return False
    if user is not None and (user.role == "admin" or job.user_id == user.id):
        return True
    return job.user_id is None and bool(key) and secrets.compare_digest(job.access_key, key)


def hits_of(job_id: int) -> list[dict]:
    with SessionLocal() as db:
        hits = db.scalars(select(Hit).where(Hit.job_id == job_id)
                          .order_by(Hit.engine, Hit.contig, Hit.start)).all()
    return [{"id": h.id, "engine": h.engine, "gene": h.gene_name, "aro": h.aro_id,
             "category": h.category, "identity": round(h.identity, 2),
             "coverage": round(h.coverage, 2), "contig": h.contig, "start": h.start,
             "end": h.end, "strand": h.strand, "drug_class": h.drug_class,
             "mechanism": h.mechanism, "family": h.gene_family} for h in hits]


def primary(hits: list[dict]) -> list[dict]:
    """Hits of one engine only (the k-mer model if present), so genes are not counted twice."""
    engines = {h["engine"] for h in hits}
    chosen = next((e for e in ENGINE_ORDER if e in engines), None)
    return [h for h in hits if h["engine"] == chosen]


def count_by(hits: list[dict], field: str) -> list[dict]:
    """Number of distinct strong genes for each ';'-separated value of a field."""
    groups: dict[str, set] = {}
    for hit in primary(hits):
        if hit["category"] == "Weak":
            continue
        for value in hit[field].split(";"):
            if value.strip():
                groups.setdefault(value.strip(), set()).add(hit["gene"])
    rows = [{"name": k, "count": len(v), "genes": sorted(v)} for k, v in groups.items()]
    return sorted(rows, key=lambda r: (-r["count"], r["name"]))


def engine_agreement(hits: list[dict]) -> float | None:
    found = {}
    for hit in hits:
        if hit["category"] != "Weak":
            found.setdefault(hit["engine"], set()).add((hit["contig"], hit["gene"]))
    if len(found) < 2:
        return None
    a, b = found.values()
    return round(100 * len(a & b) / len(a | b), 1) if a | b else 100.0


def job_summary(job: Job) -> dict:
    return {"id": job.id, "file": job.file_name, "status": job.status,
            "progress": job.progress, "step": job.step, "error": job.error,
            "engine": job.engine, "identity_min": job.identity_min,
            "coverage_min": job.coverage_min, "length": job.seq_length, "gc": job.gc_content,
            "card_version": job.card_version, "created_at": str(job.created_at),
            "finished_at": str(job.finished_at) if job.finished_at else None,
            "contigs": job.contigs, "run_times": job.run_times or {}}


def job_detail(job: Job) -> dict:
    reply = job_summary(job)
    if job.status == "finished":
        hits = hits_of(job.id)
        reply.update(hits=hits, classes=count_by(hits, "drug_class"),
                     mechanisms=count_by(hits, "mechanism"),
                     agreement=engine_agreement(hits), mutations=job.mutations or [])
    return reply


def list_jobs(user: User | None, everyone: bool = False) -> list[dict]:
    genes = func.count(Hit.gene_name.distinct())
    query = (select(Job, genes, User.email).outerjoin(Hit).outerjoin(User, Job.user_id == User.id)
             .group_by(Job.id, User.email).order_by(Job.id.desc()))
    if not everyone:
        query = query.where(Job.user_id == user.id)
    with SessionLocal() as db:
        return [{"id": j.id, "date": str(j.created_at), "file": j.file_name, "engine": j.engine,
                 "status": j.status, "genes": n, "length": j.seq_length,
                 "owner": email or "guest"} for j, n, email in db.execute(query)]


def compare_jobs(first: Job, second: Job) -> dict:
    sets = []
    for job in (first, second):
        sets.append({h["gene"]: h["drug_class"] for h in primary(hits_of(job.id))
                     if h["category"] != "Weak"})
    rows = [{"gene": g, "drug_class": sets[0].get(g) or sets[1].get(g),
             "a": g in sets[0], "b": g in sets[1]} for g in sorted(set(sets[0]) | set(sets[1]))]
    return {"a": job_summary(first), "b": job_summary(second), "rows": rows,
            "shared": sum(r["a"] and r["b"] for r in rows)}
