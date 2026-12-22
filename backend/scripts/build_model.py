"""Build the ResistoScan detection model from a CARD release and save it.

Usage (from the backend folder):
    python -m scripts.build_model                     # download the latest CARD data
    python -m scripts.build_model --archive card-data.tar.bz2
"""
import argparse
import shutil
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.detection import ResistanceModel  # noqa: E402


def download_card(target: Path) -> Path:
    if target.exists():
        return target
    print("Downloading CARD from", config.CARD_URL)
    partial = target.with_suffix(".part")
    request = urllib.request.Request(config.CARD_URL, headers={"User-Agent": "ResistoScan"})
    with urllib.request.urlopen(request, timeout=300) as reply, open(partial, "wb") as out:
        shutil.copyfileobj(reply, out)
    partial.replace(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, help="CARD data archive (card-data.tar.bz2)")
    parser.add_argument("--out", type=Path, default=config.MODEL_DIR, help="model folder")
    parser.add_argument("-k", type=int, default=config.K, help="k-mer length (odd, <= 31)")
    args = parser.parse_args()

    archive = args.archive or download_card(config.CACHE / "card-data.tar.bz2")
    begin = time.perf_counter()
    model = ResistanceModel.build(archive, args.k)
    model.save(args.out)
    print(f"Model saved to {args.out} in {time.perf_counter() - begin:.0f} s")
    for key, value in model.meta.items():
        print(f"  {key:14} {value}")


if __name__ == "__main__":
    main()
