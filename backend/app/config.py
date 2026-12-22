"""All settings in one place. Every value can be changed with an environment variable."""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent


def _path(name: str, default: Path) -> Path:
    return Path(os.environ.get(name, str(default))).resolve()


# folders
MODEL_DIR = _path("RESISTOSCAN_MODEL_DIR", BACKEND_DIR / "model")      # saved detection model
DATA_DIR = _path("RESISTOSCAN_DATA_DIR", BACKEND_DIR / "data")         # database, uploads, cache
FRONTEND_DIST = _path("RESISTOSCAN_FRONTEND_DIST", PROJECT_DIR / "frontend" / "dist")
UPLOADS = DATA_DIR / "uploads"
GENOMES = DATA_DIR / "genomes"
CACHE = DATA_DIR / "cache"
DATABASE_URL = os.environ.get("RESISTOSCAN_DATABASE_URL",
                              f"sqlite:///{(DATA_DIR / 'resistoscan.db').as_posix()}")

# analysis defaults
K = 21                                   # k-mer length used by the saved model
DEFAULT_IDENTITY = 90.0                  # minimum identity %
DEFAULT_COVERAGE = 80.0                  # minimum coverage %
WEAK_IDENTITY, WEAK_COVERAGE = 70.0, 50.0
MAX_BYTES = int(os.environ.get("RESISTOSCAN_MAX_MB", "20")) * 1024 * 1024
ALLOWED_TYPES = (".fasta", ".fa", ".fna", ".fas", ".txt")
WORKERS = int(os.environ.get("RESISTOSCAN_WORKERS", "4"))
BLAST_THREADS = int(os.environ.get("RESISTOSCAN_BLAST_THREADS", "4"))
GUEST_HOURS = int(os.environ.get("RESISTOSCAN_GUEST_HOURS", "24"))
SESSION_DAYS = int(os.environ.get("RESISTOSCAN_SESSION_DAYS", "7"))
CORS_ORIGINS = [o for o in os.environ.get(
    "RESISTOSCAN_CORS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o]

CARD_URL = "https://card.mcmaster.ca/latest/data"
NCBI_EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

DISCLAIMER = ("Results are for education and research only. "
              "They are not a clinical diagnosis.")
CARD_CREDIT = ("Reference data: Comprehensive Antibiotic Resistance Database "
               "(CARD), McMaster University, used under its academic licence.")

SAMPLES = {
    "mrsa": ("S. aureus USA300 (MRSA)", ["CP000255.1"]),
    "klebsiella": ("K. pneumoniae HS11286 (carbapenem-resistant)",
                   ["CP003200.1", "CP003223.1", "CP003224.1", "CP003225.1",
                    "CP003226.1", "CP003227.1", "CP003228.1"]),
    "ecoli": ("E. coli K-12 MG1655 (lab strain, negative control)", ["U00096.3"]),
}

for folder in (DATA_DIR, UPLOADS, GENOMES, CACHE):
    folder.mkdir(parents=True, exist_ok=True)
