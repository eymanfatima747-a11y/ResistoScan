# ResistoScan: Antibiotic Resistance Gene Detector

ResistoScan is a web tool that finds **antibiotic resistance genes** and **resistance point mutations** in bacterial DNA.
You upload a genome (FASTA) and it compares the genome with the
[Comprehensive Antibiotic Resistance Database (CARD)](https://card.mcmaster.ca). It then shows which resistance genes are
present, where they sit in the genome, and which antibiotic classes may stop working.

It is a standard two-part application:

| Part | Technology | Folder |
|---|---|---|
| **Frontend** | React 18 + Vite | [`frontend/`](frontend) |
| **Backend** | Python, FastAPI, SQLAlchemy (SQLite), NumPy, Numba | [`backend/`](backend) |
| **Detection model** | k-mer index of CARD 4.0.2, saved to disk | [`backend/model/`](backend/model) |

> Results are for education and research only. They are not a clinical diagnosis.

![New analysis](docs/screenshots/new_analysis.jpg)
![Results](docs/screenshots/results.jpg)
![Charts and genome map](docs/screenshots/charts_genome_map.jpg)

---

Full project documentation: [docs/ResistoScan_Documentation.docx](docs/ResistoScan_Documentation.docx)

## Features

- Input from a **file upload**, **pasted sequence**, **NCBI accession number**, or one of three **sample genomes**
  (MRSA, carbapenem-resistant *Klebsiella*, *E. coli* K-12 negative control).
- Input is checked line by line, and a mistake is reported with its line number.
- Two detection engines:
  - **k-mer model** (our own): the saved k-mer index plus our own Smith-Waterman alignment.
  - **BLAST+** (optional): used automatically when NCBI BLAST+ is installed. You can run both and compare them.
- **Point mutations**: 1,827 known single amino-acid changes in 239 genes, such as *gyrA* S84L for fluoroquinolone resistance.
- Results page: summary tiles, "likely resistant to" list, charts by drug class and by mechanism, an interactive
  **genome map**, a filterable gene table, and the **alignment** of each gene against CARD.
- **CSV** and **PDF** reports.
- Accounts: history, compare two analyses, delete. Guests get a private link key and their data is removed after 24 hours.
- **Admin page**: users, all analyses, and rebuilding the model from a newer CARD release.
- Background job queue (several analyses at once). A failed job never affects the others.
- Interactive API documentation at `/docs`.

## Results on real genomes

| Genome | Expected | Found |
|---|---|---|
| *S. aureus* USA300 (MRSA) | *mecA* | *mecA*, *tet(38)*, *FosB*, efflux pumps; gyrA S84L, parC S80Y |
| *K. pneumoniae* HS11286 | carbapenemase | KPC-2, CTX-M-14, TEM-1, SHV-182, rmtB, sul2, dfrA12 … |
| *E. coli* K-12 MG1655 | no acquired genes | only natural chromosomal genes (efflux pumps, *ampC*) |

The k-mer model and BLAST+ agreed on **100 %** of genes for all three samples, and on 99.3 % of genes across ten
reference genomes. A 5 Mb genome takes about 3–5 seconds per engine.

---

## Quick start

### Option A: Docker (easiest)

```bash
docker compose up --build
```

Open <http://localhost:8000>. BLAST+ is installed inside the image, so both engines are available.

### Option B: run locally

You need **Python 3.10+** and **Node.js 18+**. BLAST+ is optional: download it from
[NCBI](https://ftp.ncbi.nlm.nih.gov/blast/executables/blast+/LATEST/) and add its `bin` folder to `PATH`.

**1. Backend**

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**2. Frontend** (in a second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. Vite forwards `/api` calls to the backend on port 8000.

**Single server instead:** run `npm run build` in `frontend/`. The backend then also serves the built site at
<http://localhost:8000>.

### Create an admin account

```bash
cd backend
python -m scripts.create_admin admin@example.com
```

Or set `RESISTOSCAN_ADMIN_EMAIL` and `RESISTOSCAN_ADMIN_PASSWORD` before starting the server.

### Run the tests

```bash
cd backend
pytest
```

25 tests cover the FASTA parser, k-mers, Smith-Waterman, filtering, the saved model (including hidden and mutated genes)
and the whole API: guest access, accounts, permissions, CSV and PDF.

---

## The detection model

The model is built **once** from a CARD release and saved in `backend/model/` (about 19 MB). The backend loads it in
about a second when it starts.

| File | Contents |
|---|---|
| `meta.json` | CARD version, k, build date, counts |
| `genes.tsv.gz` | 6,059 reference resistance genes: ARO, name, family, drug class, mechanism, DNA sequence |
| `kmer_genes.npz` | sorted index of 5.7 million canonical 21-mers of those genes |
| `variants.tsv.gz`, `kmer_variants.npz` | 239 genes checked for point mutations, and their index |
| `mutations.json` | known resistance mutations per gene, e.g. `S84L` |

To rebuild it from the newest CARD release:

```bash
cd backend
python -m scripts.build_model                         # downloads CARD automatically
python -m scripts.build_model --archive card-data.tar.bz2
```

An admin can also upload a CARD archive on the Admin page. The new model is built, saved and swapped in without a restart.

### How the k-mer engine works

1. The genome is cut into overlapping 21-letter pieces (*k-mers*). Each one is stored in its **canonical** form, the
   smaller of the k-mer and its reverse complement, so both DNA strands are searched at once.
2. Each k-mer is looked up in the sorted index by binary search (`numpy.searchsorted`).
3. Matches of one gene that line up on the same diagonal (genome position − gene position) are grouped. One mutation
   destroys up to 21 k-mers, so the share needed is *coverage × identity²¹* rather than a fixed 80 %. This keeps
   mutated genes.
4. The best candidates at each position are aligned with our own **Smith-Waterman** (+2 / −3 / −5, compiled with Numba).
   The alignment gives the exact identity, coverage, position and strand.
5. Overlapping hits keep only the best one. Each hit is labelled **Perfect** (100 % over the whole gene),
   **Strict** (above your thresholds) or **Weak**.
6. For point mutations, genes such as *gyrA* are found the same way, the listed codons are translated, and a mutation
   is reported only where our genome has the changed amino acid and the CARD reference has the normal one.

---

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>React app] -- REST /api --> A[FastAPI<br/>app/api.py]
    A --> S[AnalysisService<br/>job queue]
    S --> K[k-mer engine<br/>+ Smith-Waterman]
    S --> B[BLAST+ engine<br/>optional]
    S --> M[Point-mutation check]
    K & M --> MD[(Saved model<br/>backend/model)]
    S --> DB[(SQLite<br/>users, jobs, hits)]
    A --> R[CSV / PDF reports]
    A --> N[NCBI E-utilities<br/>sample & accession download]
```

### Project layout

```
resistoscan/
├── backend/
│   ├── app/
│   │   ├── main.py            FastAPI app, startup, serves the built frontend
│   │   ├── api.py             all REST endpoints (/api/...)
│   │   ├── config.py          settings (environment variables)
│   │   ├── database.py        SQLAlchemy tables: User, LoginSession, Job, Hit
│   │   ├── auth.py            register / login / logout, bcrypt, session tokens
│   │   ├── sequences.py       FASTA parsing and validation, NCBI download
│   │   ├── service.py         job queue, running analyses, reading results
│   │   ├── reports.py         CSV and PDF (ReportLab + Matplotlib)
│   │   └── detection/
│   │       ├── model.py       ResistanceModel: build / save / load, point mutations
│   │       ├── kmer.py        KmerIndex + KmerEngine
│   │       ├── alignment.py   Smith-Waterman (team-written)
│   │       ├── blast.py       BLAST+ engine
│   │       └── base.py        engine interface, overlap filter, labels
│   ├── model/                 the saved detection model
│   ├── scripts/               build_model.py, create_admin.py
│   ├── tests/                 pytest tests
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx            layout, navigation, login state
│   │   ├── api.js             fetch wrapper (token + guest keys)
│   │   ├── pages/             NewAnalysis, JobPage, History, Login, Admin, About
│   │   └── components/        Results, BarList, GenomeMap, terms
│   ├── package.json
│   └── vite.config.js
├── docs/screenshots/
├── Dockerfile
└── docker-compose.yml
```

### API overview

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/info` | model and CARD version, engines, samples |
| POST | `/api/inspect` | check input: records, length, GC % |
| POST | `/api/jobs` | start an analysis (file / text / accession / sample) |
| GET | `/api/jobs/{id}/status` | progress |
| GET | `/api/jobs/{id}` | full results |
| GET | `/api/jobs/{id}/hits/{hit}` | alignment of one gene |
| GET | `/api/jobs/{id}/report.csv`, `/report.pdf` | reports |
| POST | `/api/jobs/{id}/cancel`, DELETE `/api/jobs/{id}` | cancel / delete |
| GET | `/api/jobs` | history (logged in) |
| GET | `/api/compare?a=&b=` | compare two analyses |
| POST | `/api/auth/register`, `/login`, `/logout`, GET `/api/auth/me` | accounts |
| GET | `/api/admin/overview`, POST `/api/admin/users/{id}/disable`, POST `/api/admin/model` | admin |

Logged-in requests send `Authorization: Bearer <token>`. Guests send `X-Job-Key: <key>` for their own analysis.

### Configuration

| Variable | Default | Meaning |
|---|---|---|
| `RESISTOSCAN_DATA_DIR` | `backend/data` | database, uploads, genome cache |
| `RESISTOSCAN_MODEL_DIR` | `backend/model` | saved model |
| `RESISTOSCAN_DATABASE_URL` | SQLite in the data folder | any SQLAlchemy URL |
| `RESISTOSCAN_WORKERS` | `4` | analyses that run at the same time |
| `RESISTOSCAN_MAX_MB` | `20` | upload limit |
| `RESISTOSCAN_GUEST_HOURS` | `24` | guest results are deleted after this |
| `RESISTOSCAN_CORS` | `http://localhost:5173` | allowed frontend origins |

---

## Limitations

- Only genes and mutations already in CARD can be detected.
- A detected gene is not proof that it is switched on; confirm results in the laboratory.
- Point-mutation checking covers single amino-acid substitutions only.
- The "likely resistant to" list also counts natural chromosomal genes such as efflux pumps.

## Credits

Team: **Aqsa** (FA23-BSI-008), **Eyman Fatima** (FA23-BSI-019), **Maheen Fatima** (FA23-BSI-034).
Supervisor: **Dr. Saira Amir**.

Reference data: Comprehensive Antibiotic Resistance Database (CARD), McMaster University, used under its academic licence.
Alcock *et al.*, "CARD 2023", *Nucleic Acids Research* 51 (2023) D690–D699. CARD data are free for academic use. Commercial
use needs a licence from CARD.
