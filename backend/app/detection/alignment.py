"""Smith-Waterman local alignment, written by the team (no library aligner).

Scoring: +2 match, -3 mismatch, -5 gap. Numba only compiles the loop to machine code.
"""
import numpy as np

try:
    from numba import njit
except ImportError:  # pragma: no cover - runs slower but still works without numba
    def njit(*args, **kwargs):
        if args and callable(args[0]):
            return args[0]
        return lambda function: function

MATCH, MISMATCH, GAP = 2, -3, -5

ENCODE = np.full(256, 4, dtype=np.uint8)          # 4 = N / unknown
for _value, _base in enumerate("ACGT"):
    ENCODE[ord(_base)] = _value                    # A=0 C=1 G=2 T=3
    ENCODE[ord(_base.lower())] = _value


def to_numbers(sequence: str) -> np.ndarray:
    """Convert a DNA string to an array of small numbers."""
    return ENCODE[np.frombuffer(sequence.encode("ascii"), dtype=np.uint8)]


def reverse_complement(sequence: str) -> str:
    """Return the opposite DNA strand (gaps are kept)."""
    return sequence.translate(str.maketrans("ACGTN-", "TGCAN-"))[::-1]


@njit(nogil=True)
def fill_table(a, b, match, mismatch, gap):
    """Fill the score table; return the best score, its cell and the moves."""
    rows, cols = len(a), len(b)
    moves = np.zeros((rows + 1, cols + 1), dtype=np.uint8)
    previous = np.zeros(cols + 1, dtype=np.int32)
    current = np.zeros(cols + 1, dtype=np.int32)
    best, best_i, best_j = 0, 0, 0
    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            same = a[i - 1] == b[j - 1] and a[i - 1] < 4      # N never matches
            score, move = 0, 0                                # 0 = stop
            diagonal = previous[j - 1] + (match if same else mismatch)
            if diagonal > score:
                score, move = diagonal, 1                     # 1 = diagonal
            if previous[j] + gap > score:
                score, move = previous[j] + gap, 2            # 2 = up
            if current[j - 1] + gap > score:
                score, move = current[j - 1] + gap, 3         # 3 = left
            current[j], moves[i, j] = score, move
            if score > best:
                best, best_i, best_j = score, i, j
        previous, current = current, previous
        current[0] = 0
    return best, best_i, best_j, moves


def smith_waterman(query: str, reference: str) -> dict:
    """Align two DNA strings locally and describe the best alignment."""
    score, i, j, moves = fill_table(to_numbers(query), to_numbers(reference),
                                    MATCH, MISMATCH, GAP)
    query_end, ref_end = i, j
    top, bottom = [], []
    while moves[i, j]:                                        # walk back to a zero
        move = moves[i, j]
        if move == 1:
            i, j = i - 1, j - 1
            top.append(query[i])
            bottom.append(reference[j])
        elif move == 2:
            i -= 1
            top.append(query[i])
            bottom.append("-")
        else:
            j -= 1
            top.append("-")
            bottom.append(reference[j])
    query_aln, ref_aln = "".join(reversed(top)), "".join(reversed(bottom))
    same = sum(x == y for x, y in zip(query_aln, ref_aln))
    return {"score": int(score), "identity": 100 * same / max(len(ref_aln), 1),
            "query_start": i, "query_end": query_end,         # 0-based, end open
            "ref_start": j, "ref_end": ref_end,
            "query_aln": query_aln, "ref_aln": ref_aln}


def format_alignment(query_aln: str, ref_aln: str, width: int = 60) -> str:
    """Return the alignment as text, with | under every match."""
    lines = []
    for i in range(0, len(ref_aln), width):
        q, r = query_aln[i:i + width], ref_aln[i:i + width]
        middle = "".join("|" if a == b else " " for a, b in zip(q, r))
        lines += [f"Input {q}", f"      {middle}", f"CARD  {r}", ""]
    return "\n".join(lines)
