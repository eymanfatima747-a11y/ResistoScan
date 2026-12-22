"""Detection engine A: NCBI BLAST+ (optional, used only when blastn is installed)."""
import shutil
import subprocess
import tempfile
from pathlib import Path

from .alignment import reverse_complement
from .base import DetectionEngine


def blast_available() -> bool:
    return shutil.which("blastn") is not None and shutil.which("makeblastdb") is not None


class BlastEngine(DetectionEngine):
    name = "blast"
    FIELDS = "qseqid sseqid pident length qstart qend sstart send slen score qseq sseq"

    def __init__(self, sequences, cache_dir: Path, version: str, threads: int = 4):
        self.threads = threads
        folder = Path(cache_dir) / f"blastdb_{version.replace('.', '_')}"
        folder.mkdir(parents=True, exist_ok=True)
        self.database = str(folder / "card.fasta")
        if not (folder / "card.fasta.nsq").exists() and not (folder / "card.fasta.00.nsq").exists():
            with open(self.database, "w") as output:       # gene number = its id
                for number, sequence in enumerate(sequences):
                    output.write(f">{number}\n{sequence}\n")
            self._run(["makeblastdb", "-in", self.database, "-dbtype", "nucl"])

    @staticmethod
    def _run(command):
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"{command[0]} failed: {result.stderr.strip()[:300]}")

    def detect(self, records, identity_min, coverage_min, progress=None):
        names = list(records)
        hits = []
        with tempfile.TemporaryDirectory() as folder:
            query, table = Path(folder) / "query.fasta", Path(folder) / "hits.tsv"
            with open(query, "w") as output:
                for number, name in enumerate(names):
                    output.write(f">{number}\n{records[name]}\n")
            self._run(["blastn", "-task", "blastn", "-word_size", "20",
                       "-query", str(query), "-db", self.database,
                       "-out", str(table), "-outfmt", "6 " + self.FIELDS,
                       "-reward", "2", "-penalty", "-3", "-gapopen", "5",
                       "-gapextend", "2", "-evalue", "1e-10", "-dust", "no",
                       "-perc_identity", str(identity_min),
                       "-max_target_seqs", "20000", "-num_threads", str(self.threads)])
            with open(table) as handle:
                for line in handle:
                    row = dict(zip(self.FIELDS.split(), line.rstrip("\n").split("\t")))
                    s_start, s_end = int(row["sstart"]), int(row["send"])
                    coverage = 100 * (abs(s_end - s_start) + 1) / int(row["slen"])
                    if coverage < coverage_min:
                        continue
                    strand = "+" if s_start <= s_end else "-"
                    query_aln, ref_aln = row["qseq"], row["sseq"]
                    if strand == "-":                      # show the gene forwards
                        query_aln, ref_aln = reverse_complement(query_aln), reverse_complement(ref_aln)
                    same = sum(a == b for a, b in zip(query_aln, ref_aln))
                    hits.append({
                        "gene_index": int(row["sseqid"]), "contig": names[int(row["qseqid"])],
                        "start": int(row["qstart"]), "end": int(row["qend"]), "strand": strand,
                        "identity": 100 * same / len(ref_aln), "coverage": coverage,
                        "score": float(row["score"]), "query_aln": query_aln, "ref_aln": ref_aln})
        if progress:
            progress(1.0)
        return hits
