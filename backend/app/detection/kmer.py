"""Our own k-mer detection engine.

A k-mer is a short piece of DNA of length k. We keep the canonical form (the smaller of
the k-mer and its reverse complement) so both strands are searched at once. The index of
all CARD k-mers is built once, saved to disk as part of the model, and loaded at startup.
"""
from pathlib import Path

import numpy as np

from .alignment import reverse_complement, smith_waterman, to_numbers
from .base import DetectionEngine, overlap_share


def canonical_kmers(sequence: str, k: int):
    """Return (codes, is_forward, is_valid) for every k-mer of a sequence."""
    numbers = to_numbers(sequence)
    count = len(numbers) - k + 1
    if count <= 0:
        return np.zeros(0, np.int64), np.zeros(0, bool), np.zeros(0, bool)
    unknown = numbers > 3
    bases = np.where(unknown, 0, numbers).astype(np.int64)
    forward, reverse = np.zeros(count, np.int64), np.zeros(count, np.int64)
    for j in range(k):                                     # 2 bits per base
        window = bases[j:j + count]
        forward = forward * 4 + window
        reverse += (3 - window) << (2 * j)                 # 3 - base = complement
    n_before = np.concatenate([[0], np.cumsum(unknown)])
    valid = n_before[k:] == n_before[:count]               # k-mers without N
    return np.minimum(forward, reverse), forward <= reverse, valid


class KmerIndex:
    """Sorted table of every k-mer of every reference gene (the saved model)."""

    def __init__(self, k, codes, owners, positions, forward, kmers_per_gene):
        self.k = int(k)
        self.codes = codes
        self.owners = owners
        self.positions = positions
        self.forward = forward
        self.kmers_per_gene = kmers_per_gene

    @classmethod
    def build(cls, sequences, k=21):
        """Create the index from a list of gene sequences."""
        if k % 2 == 0 or k > 31:
            raise ValueError("k must be odd and not larger than 31.")
        codes, owners, positions, forward = [], [], [], []
        per_gene = np.ones(len(sequences), np.int32)
        for number, sequence in enumerate(sequences):
            code, is_forward, valid = canonical_kmers(sequence, k)
            place = np.flatnonzero(valid)
            codes.append(code[place])
            forward.append(is_forward[place])
            positions.append(place.astype(np.int32))
            owners.append(np.full(len(place), number, np.int32))
            per_gene[number] = max(len(place), 1)
        codes = np.concatenate(codes)
        order = np.argsort(codes, kind="stable")           # sorted = fast search
        return cls(k, codes[order], np.concatenate(owners)[order],
                   np.concatenate(positions)[order], np.concatenate(forward)[order],
                   per_gene)

    def save(self, path: Path):
        """Write the index as a compressed NumPy file."""
        np.savez_compressed(path, k=np.int32(self.k), codes=self.codes,
                            owners=self.owners.astype(np.uint16 if self.owners.max() < 65535
                                                      else np.int32),
                            positions=self.positions, forward=self.forward,
                            kmers_per_gene=self.kmers_per_gene)

    @classmethod
    def load(cls, path: Path):
        """Read an index written by save()."""
        with np.load(path) as data:
            return cls(int(data["k"]), data["codes"].astype(np.int64),
                       data["owners"].astype(np.int32), data["positions"].astype(np.int32),
                       data["forward"].astype(bool), data["kmers_per_gene"])

    def __len__(self):
        return len(self.codes)


class KmerEngine(DetectionEngine):
    name = "kmer"
    MAX_PER_PLACE = 5                                      # candidates to align per place
    PADDING = 60                                           # extra bases on each side

    def __init__(self, index: KmerIndex, genes):
        self.index, self.genes, self.k = index, genes, index.k
        self.lengths = genes["sequence_length"].to_numpy()
        self.sequences = genes["sequence"].tolist()

    def find_candidates(self, sequence, min_share):
        """Find genes whose k-mers line up at one place of the sequence."""
        ix = self.index
        code, is_forward, valid = canonical_kmers(sequence, self.k)
        place = np.flatnonzero(valid)
        if len(place) == 0:
            return []
        code, is_forward = code[place], is_forward[place]
        left = np.searchsorted(ix.codes, code)
        found = ix.codes[np.minimum(left, len(ix.codes) - 1)] == code
        code, is_forward, place, left = code[found], is_forward[found], place[found], left[found]
        if len(place) == 0:
            return []
        counts = np.searchsorted(ix.codes, code, side="right") - left

        # one row for every (genome k-mer, gene k-mer) pair
        first = np.repeat(left - (np.cumsum(counts) - counts), counts)
        row = first + np.arange(counts.sum())
        genome_pos = np.repeat(place, counts)
        gene, gene_pos = ix.owners[row], ix.positions[row]
        plus = np.repeat(is_forward, counts) == ix.forward[row]

        # k-mers of one gene copy share the same diagonal
        diagonal = np.where(plus, genome_pos - gene_pos, genome_pos + gene_pos)
        order = np.lexsort((diagonal, plus, gene))
        gene, plus, diagonal, genome_pos = gene[order], plus[order], diagonal[order], genome_pos[order]
        new_group = np.ones(len(gene), bool)
        new_group[1:] = ((gene[1:] != gene[:-1]) | (plus[1:] != plus[:-1])
                         | (np.diff(diagonal) > 30))       # allow indels up to 30 bases
        begin = np.flatnonzero(new_group)
        finish = np.append(begin[1:], len(gene)) - 1
        group = np.cumsum(new_group) - 1                   # count each genome k-mer once
        once = np.unique(group * (len(sequence) + 1) + genome_pos)
        shared = np.bincount(once // (len(sequence) + 1))
        share = shared / ix.kmers_per_gene[gene[begin]]
        return [{"gene": int(gene[b]), "plus": bool(plus[b]), "shared": int(n),
                 "low": int(diagonal[b]), "high": int(diagonal[f])}
                for b, f, n, s in zip(begin, finish, shared, share) if s >= min_share]

    def pick_best(self, candidates):
        """Keep only the strongest few candidates at each place."""
        chosen = []
        for item in sorted(candidates, key=lambda c: (-c["shared"], self.lengths[c["gene"]])):
            length = int(self.lengths[item["gene"]])
            if item["plus"]:
                item["from"], item["to"] = item["low"], item["high"] + length
            else:
                item["from"] = item["low"] - (length - self.k)
                item["to"] = item["high"] + self.k
            rivals = sum(overlap_share(item["from"], item["to"], c["from"], c["to"]) > 0.5
                         for c in chosen)
            if rivals < self.MAX_PER_PLACE:
                chosen.append(item)
        return chosen

    def detect(self, records, identity_min, coverage_min, progress=None):
        # one mutation destroys up to k k-mers, so the share needed is coverage x identity^k
        min_share = max(coverage_min / 100 * (identity_min / 100) ** self.k, 0.03)
        hits = []
        for done, (name, sequence) in enumerate(records.items(), start=1):
            for item in self.pick_best(self.find_candidates(sequence, min_share)):
                number = item["gene"]
                low = max(item["from"] - self.PADDING, 0)
                high = min(item["to"] + self.PADDING, len(sequence))
                window = sequence[low:high]
                if not item["plus"]:
                    window = reverse_complement(window)
                result = smith_waterman(window, self.sequences[number])
                coverage = 100 * (result["ref_end"] - result["ref_start"]) / self.lengths[number]
                if result["identity"] < identity_min or coverage < coverage_min:
                    continue
                if item["plus"]:
                    start, end = low + result["query_start"], low + result["query_end"]
                else:                                      # back to + strand coordinates
                    start, end = high - result["query_end"], high - result["query_start"]
                hits.append({
                    "gene_index": number, "contig": name, "start": start + 1, "end": end,
                    "strand": "+" if item["plus"] else "-",
                    "identity": result["identity"], "coverage": float(coverage),
                    "score": float(result["score"]), "query_aln": result["query_aln"],
                    "ref_aln": result["ref_aln"]})
            if progress:
                progress(done / len(records))
        return hits
