"""REST API used by the React frontend. All routes start with /api."""
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select

from . import auth, config, reports
from .database import Hit, SessionLocal, User
from .detection import format_alignment
from .sequences import InputError, check_file_name, fetch_ncbi, input_stats, parse_fasta, sample_text
from .service import (AnalysisService, can_open, compare_jobs, get_job, job_detail, job_summary,
                      list_jobs)

router = APIRouter(prefix="/api")


# dependencies ------------------------------------------------------------
def service(request: Request) -> AnalysisService:
    return request.app.state.service


def bearer(authorization: str = Header("")) -> str:
    return authorization.removeprefix("Bearer ").strip()


def optional_user(token: str = Depends(bearer)) -> User | None:
    return auth.user_for_token(token)


def member(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(401, "Please log in first.")
    return user


def admin(user: User = Depends(member)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Only an administrator can do this.")
    return user


def open_job(job_id: int, user: User | None = Depends(optional_user),
             x_job_key: str = Header("")):
    job = get_job(job_id)
    if not can_open(job, user, x_job_key):
        raise HTTPException(404, "This analysis does not exist or is not yours.")
    return job


async def read_input(file, text, accession, sample) -> tuple[str, str]:
    """Get the sequence from whichever input the user filled in."""
    if file is not None and file.filename:
        check_file_name(file.filename)
        data = await file.read(config.MAX_BYTES + 1)
        if len(data) > config.MAX_BYTES:
            raise InputError(f"Input is larger than the {config.MAX_BYTES // 2**20} MB limit.")
        return data.decode("utf-8", errors="replace"), file.filename
    if sample:
        return await run_in_threadpool(sample_text, sample), f"{sample}.fasta"
    if accession.strip():
        return await run_in_threadpool(fetch_ncbi, accession), f"{accession.strip().split()[0]}.fasta"
    return text, "pasted.fasta"


# general -----------------------------------------------------------------
@router.get("/health")
def health():
    return {"ok": True}


@router.get("/info")
def info(svc: AnalysisService = Depends(service)):
    return svc.info()


# accounts ----------------------------------------------------------------
class Credentials(BaseModel):
    email: str
    password: str


def _session(token: str, user: User) -> dict:
    return {"token": token, "user": {"id": user.id, "email": user.email, "role": user.role}}


@router.post("/auth/register")
def register(body: Credentials):
    auth.register(body.email, body.password)
    return _session(*auth.login(body.email, body.password))


@router.post("/auth/login")
def login(body: Credentials):
    return _session(*auth.login(body.email, body.password))


@router.post("/auth/logout")
def logout(token: str = Depends(bearer)):
    auth.logout(token)
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(member)):
    return {"id": user.id, "email": user.email, "role": user.role}


# analyses ----------------------------------------------------------------
@router.post("/inspect")
async def inspect(file: UploadFile | None = File(None), text: str = Form(""),
                  accession: str = Form(""), sample: str = Form("")):
    content, name = await read_input(file, text, accession, sample)
    return {"name": name, **input_stats(parse_fasta(content))}


@router.post("/jobs")
async def submit(file: UploadFile | None = File(None), text: str = Form(""),
                 accession: str = Form(""), sample: str = Form(""),
                 engine: str = Form("both"), identity: float = Form(config.DEFAULT_IDENTITY),
                 coverage: float = Form(config.DEFAULT_COVERAGE), weak: bool = Form(False),
                 user: User | None = Depends(optional_user),
                 svc: AnalysisService = Depends(service)):
    content, name = await read_input(file, text, accession, sample)
    job = await run_in_threadpool(svc.submit, content, name, engine, user.id if user else None,
                                  identity, coverage, weak)
    return {"id": job.id, "key": job.access_key if user is None else ""}


@router.get("/jobs")
def history(user: User = Depends(member)):
    return list_jobs(user)


@router.get("/jobs/{job_id}")
def job(job=Depends(open_job)):
    return job_detail(job)


@router.get("/jobs/{job_id}/status")
def job_status(job=Depends(open_job)):
    return job_summary(job)


@router.get("/jobs/{job_id}/hits/{hit_id}")
def alignment(hit_id: int, job=Depends(open_job)):
    with SessionLocal() as db:
        hit = db.get(Hit, hit_id)
    if hit is None or hit.job_id != job.id:
        raise HTTPException(404, "No such gene in this analysis.")
    return {"alignment": format_alignment(hit.query_aln, hit.ref_aln),
            "length": len(hit.ref_aln.replace("-", "")),
            "gaps": hit.query_aln.count("-") + hit.ref_aln.count("-"),
            "mismatches": sum(a != b and "-" not in (a, b) for a, b in zip(hit.query_aln, hit.ref_aln))}


@router.post("/jobs/{job_id}/cancel")
def cancel(job=Depends(open_job), svc: AnalysisService = Depends(service)):
    svc.cancel(job)
    return {"ok": True}


@router.delete("/jobs/{job_id}")
def delete(job=Depends(open_job), svc: AnalysisService = Depends(service)):
    svc.delete(job)
    return {"ok": True}


def _finished(job):
    if job.status != "finished":
        raise InputError("Reports are available only for finished analyses.")
    return job


@router.get("/jobs/{job_id}/report.csv")
def report_csv(job=Depends(open_job)):
    return Response(reports.export_csv(_finished(job)), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="resistoscan_{job.id}.csv"'})


@router.get("/jobs/{job_id}/report.pdf")
async def report_pdf(job=Depends(open_job)):
    pdf = await run_in_threadpool(reports.export_pdf, _finished(job))
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="resistoscan_{job.id}.pdf"'})


@router.get("/compare")
def compare(a: int, b: int, user: User = Depends(member)):
    first, second = get_job(a), get_job(b)
    if not (can_open(first, user, None) and can_open(second, user, None)):
        raise HTTPException(404, "This analysis does not exist or is not yours.")
    return compare_jobs(first, second)


# admin -------------------------------------------------------------------
@router.get("/admin/overview")
def admin_overview(user: User = Depends(admin), svc: AnalysisService = Depends(service)):
    with SessionLocal() as db:
        users = [{"id": u.id, "email": u.email, "role": u.role, "active": u.active,
                  "created_at": str(u.created_at)} for u in db.scalars(select(User))]
    return {"jobs": list_jobs(user, everyone=True), "users": users, "model": svc.info()}


@router.post("/admin/users/{user_id}/disable")
def admin_disable(user_id: int, user: User = Depends(admin)):
    if user_id == user.id:
        raise InputError("You cannot disable your own account.")
    auth.disable_user(user_id)
    return {"ok": True}


@router.post("/admin/model")
async def admin_model(file: UploadFile = File(), user: User = Depends(admin),
                      svc: AnalysisService = Depends(service)):
    data = await file.read(200 * 2**20)
    version = await run_in_threadpool(svc.update_model, data)
    return {"card_version": version}
