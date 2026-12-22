"""Reading and checking FASTA input, and fetching genomes from NCBI."""
import re
import shutil
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import config


class InputError(ValueError):
    """The user's input is not valid; the message is shown to the user."""


def parse_fasta(text: str) -> dict:
    """Return {contig name: sequence}; raise InputError with the line number of a mistake."""
    if len(text) > config.MAX_BYTES:
        raise InputError(f"Input is larger than the {config.MAX_BYTES // 2**20} MB limit.")
    if not text.strip():
        raise InputError("Input is empty.")
    offset = 0
    if not text.lstrip().startswith(">"):                    # plain pasted DNA
        text, offset = ">pasted_sequence\n" + text, 1
    records, name = {}, None
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        if line.startswith(">"):
            words = line[1:].split()
            name = words[0][:150] if words else f"contig_{number}"
            if name in records:
                name = f"{name}_{number}"
            records[name] = []
            continue
        line = line.upper()
        wrong = re.search(r"[^ACGTN]", line)
        if wrong:
            raise InputError(f"Line {number - offset}: character '{wrong.group()}' is not "
                             "allowed. Use only A, C, G, T and N.")
        records[name].append(line)
    records = {n: "".join(parts) for n, parts in records.items()}
    empty = [n for n, sequence in records.items() if not sequence]
    if empty:
        raise InputError(f"Record '{empty[0]}' has no sequence.")
    return records


def check_file_name(file_name: str):
    if not file_name.lower().endswith(config.ALLOWED_TYPES):
        raise InputError("File type must be one of: " + ", ".join(config.ALLOWED_TYPES))


def input_stats(records: dict) -> dict:
    total = sum(len(s) for s in records.values())
    gc = sum(s.count("G") + s.count("C") for s in records.values())
    known = total - sum(s.count("N") for s in records.values())
    return {"records": len(records), "total_length": total,
            "gc_content": round(100 * gc / max(known, 1), 2),
            "contigs": [{"name": n, "length": len(s)} for n, s in list(records.items())[:50]]}


def to_fasta(records: dict) -> str:
    return "".join(f">{n}\n{s}\n" for n, s in records.items())


def _download(url: str, target: Path, tries: int = 4) -> Path:
    if target.exists():
        return target
    partial = target.with_name(target.name + ".part")
    for attempt in range(1, tries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "ResistoScan"})
            with urllib.request.urlopen(request, timeout=180) as reply, open(partial, "wb") as out:
                shutil.copyfileobj(reply, out)
            partial.replace(target)
            return target
        except OSError as error:
            if attempt == tries:
                raise InputError(f"Download from NCBI failed: {error}") from error
            time.sleep(2 * attempt)


ACCESSION = re.compile(r"[A-Z]{1,6}_?[A-Z]{0,4}\d{5,12}(\.\d+)?")


def fetch_ncbi(accessions) -> str:
    """FASTA text for one or more NCBI nucleotide accession numbers (cached on disk)."""
    if isinstance(accessions, str):
        accessions = [a for a in re.split(r"[\s,;]+", accessions) if a]
    if not accessions:
        raise InputError("Enter an accession number.")
    if len(accessions) > 20:
        raise InputError("At most 20 accession numbers at a time.")
    parts = []
    for accession in accessions:
        accession = accession.strip().upper()
        if not ACCESSION.fullmatch(accession):
            raise InputError(f"'{accession}' is not a valid accession number.")
        query = urllib.parse.urlencode({"db": "nuccore", "id": accession,
                                        "rettype": "fasta", "retmode": "text"})
        path = _download(f"{config.NCBI_EFETCH}?{query}", config.GENOMES / f"{accession}.fasta")
        text = path.read_text(errors="replace")
        if not text.startswith(">"):
            path.unlink()
            raise InputError(f"NCBI has no sequence for '{accession}'.")
        parts.append(text.strip() + "\n")
    return "".join(parts)


def sample_text(name: str) -> str:
    if name not in config.SAMPLES:
        raise InputError("Unknown sample genome.")
    return fetch_ncbi(config.SAMPLES[name][1])
