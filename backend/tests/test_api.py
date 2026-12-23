import time

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def genome(tet_a, background):
    return ">contig1\n" + background[:60_000] + tet_a + background[60_000:120_000] + "\n"


def wait(client, job_id, headers):
    for _ in range(600):
        job = client.get(f"/api/jobs/{job_id}/status", headers=headers).json()
        if job["status"] not in ("queued", "running"):
            return job
        time.sleep(0.2)
    raise AssertionError("job did not finish")


def test_info(client):
    info = client.get("/api/info").json()
    assert info["card_version"] and "kmer" in info["engines"]


def test_bad_input_is_refused(client):
    reply = client.post("/api/jobs", data={"text": ">t\nATGC\nATZC"})
    assert reply.status_code == 400 and "Line 3" in reply.json()["detail"]


def test_wrong_file_type(client):
    reply = client.post("/api/jobs", files={"file": ("virus.exe", b"MZ")})
    assert reply.status_code == 400


def test_large_genome_is_accepted_as_file(client):
    # the web page sends pasted DNA this way, because text fields are limited to 1 MB
    genome = b">big\n" + b"ACGT" * 1_250_000
    reply = client.post("/api/inspect", files={"file": ("pasted.fasta", genome)})
    assert reply.status_code == 200 and reply.json()["total_length"] == 5_000_000


def test_guest_analysis(client, genome):
    reply = client.post("/api/jobs", data={"text": genome, "engine": "kmer"})
    assert reply.status_code == 200
    job_id, key = reply.json()["id"], reply.json()["key"]
    headers = {"X-Job-Key": key}
    assert wait(client, job_id, headers)["status"] == "finished"

    job = client.get(f"/api/jobs/{job_id}", headers=headers).json()
    assert [h["gene"] for h in job["hits"]] == ["tet(A)"]
    assert job["classes"] and job["hits"][0]["category"] == "Perfect"

    hit_id = job["hits"][0]["id"]
    assert "|||" in client.get(f"/api/jobs/{job_id}/hits/{hit_id}", headers=headers).json()["alignment"]
    csv = client.get(f"/api/jobs/{job_id}/report.csv", headers=headers)
    assert csv.status_code == 200 and "tet(A)" in csv.text
    pdf = client.get(f"/api/jobs/{job_id}/report.pdf", headers=headers)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

    assert client.get(f"/api/jobs/{job_id}").status_code == 404          # no key
    assert client.get(f"/api/jobs/{job_id}", headers={"X-Job-Key": "wrong"}).status_code == 404
    assert client.delete(f"/api/jobs/{job_id}", headers=headers).status_code == 200


def test_accounts_and_history(client, genome):
    creds = {"email": "student@example.com", "password": "a-long-password"}
    session = client.post("/api/auth/register", json=creds).json()
    headers = {"Authorization": f"Bearer {session['token']}"}
    assert client.post("/api/auth/register", json=creds).status_code == 400   # duplicate
    assert client.post("/api/auth/login", json={**creds, "password": "wrong-pass"}).status_code == 400

    job_id = client.post("/api/jobs", data={"text": genome, "engine": "kmer"}, headers=headers).json()["id"]
    assert wait(client, job_id, headers)["status"] == "finished"
    history = client.get("/api/jobs", headers=headers).json()
    assert history[0]["id"] == job_id and history[0]["genes"] == 1

    other = client.post("/api/auth/register", json={"email": "other@example.com",
                                                     "password": "another-password"}).json()
    assert client.get(f"/api/jobs/{job_id}",
                      headers={"Authorization": f"Bearer {other['token']}"}).status_code == 404
    assert client.get("/api/admin/overview", headers=headers).status_code == 403
    assert client.get("/api/jobs").status_code == 401
    client.post("/api/auth/logout", headers=headers)
    assert client.get("/api/auth/me", headers=headers).status_code == 401
