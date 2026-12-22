"""Shared pieces of the detection engines."""
from abc import ABC, abstractmethod


class DetectionEngine(ABC):
    """Common interface: every engine turns contigs into a list of hit dictionaries.

    A hit has: gene_index, contig, start, end (1-based, inclusive), strand, identity,
    coverage, score, query_aln, ref_aln.
    """
    name = "engine"

    @abstractmethod
    def detect(self, records: dict, identity_min: float, coverage_min: float,
               progress=None) -> list:
        ...


def overlap_share(start_a, end_a, start_b, end_b):
    """Overlap of two regions as a share of the shorter one."""
    shared = min(end_a, end_b) - max(start_a, start_b)
    return max(shared, 0) / max(min(end_a - start_a, end_b - start_b), 1)


def clean_hits(hits, identity_min, coverage_min):
    """Keep the best hit at every place and label it Perfect, Strict or Weak."""
    order = sorted(hits, key=lambda h: (-h["score"], -h["identity"], h["gene_index"]))
    kept = []
    for hit in order:
        if any(hit["contig"] == other["contig"]
               and overlap_share(hit["start"] - 1, hit["end"],
                                 other["start"] - 1, other["end"]) > 0.5
               for other in kept):
            continue
        if hit["identity"] >= 99.9999 and hit["coverage"] >= 99.9999:
            hit["category"] = "Perfect"
        elif hit["identity"] >= identity_min and hit["coverage"] >= coverage_min:
            hit["category"] = "Strict"
        else:
            hit["category"] = "Weak"
        kept.append(hit)
    return sorted(kept, key=lambda h: (h["contig"], h["start"]))
