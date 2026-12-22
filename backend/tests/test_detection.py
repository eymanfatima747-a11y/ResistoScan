import random

import pytest

from app.detection import (canonical_kmers, clean_hits, reverse_complement, smith_waterman)
from app.detection.alignment import GAP, MATCH
from app.sequences import InputError, check_file_name, input_stats, parse_fasta


def test_parser_reads_many_records():
    assert parse_fasta(">a x\nac\nGT\n>b\nNN") == {"a": "ACGT", "b": "NN"}


def test_parser_reports_line_number():
    with pytest.raises(InputError, match="Line 3"):
        parse_fasta(">a\nACGT\nAC-T")
    with pytest.raises(InputError, match="Line 2"):
        parse_fasta("ACGT\nACXT")


@pytest.mark.parametrize("bad", ["", "   ", ">only_header"])
def test_parser_rejects_empty(bad):
    with pytest.raises(InputError):
        parse_fasta(bad)


def test_wrong_file_type():
    with pytest.raises(InputError):
        check_file_name("program.exe")


def test_gc_content_ignores_n():
    assert input_stats({"a": "GGAANN"})["gc_content"] == 50.0


def test_reverse_complement():
    assert reverse_complement("AACGTN") == "NACGTT"


def test_canonical_kmers_same_on_both_strands(tet_a):
    one = canonical_kmers(tet_a[:300], 21)[0]
    two = canonical_kmers(reverse_complement(tet_a[:300]), 21)[0]
    assert sorted(one.tolist()) == sorted(two.tolist())


def test_kmers_with_n_are_skipped():
    assert not canonical_kmers("A" * 10 + "N" + "A" * 10, 21)[2].any()


def test_smith_waterman_exact():
    result = smith_waterman("TTTACGTACGTTT", "ACGTACG")
    assert (result["score"], result["query_start"], result["identity"]) == (14, 3, 100)


def test_smith_waterman_gap():
    left, right = "ACGTTGCAACGG", "TTGACCATGCAA"
    result = smith_waterman(left + right, left + "G" + right)
    assert result["query_aln"].count("-") == 1
    assert result["score"] == 24 * MATCH + GAP


def test_overlap_keeps_best_score():
    hit = {"contig": "c", "start": 1, "end": 100, "identity": 95.0, "coverage": 100.0,
           "gene_index": 1, "score": 50}
    better = {**hit, "gene_index": 2, "score": 90, "identity": 100.0}
    kept = clean_hits([hit, better], 90, 80)
    assert [(h["gene_index"], h["category"]) for h in kept] == [(2, "Perfect")]


def test_weak_label():
    hit = {"contig": "c", "start": 1, "end": 100, "identity": 75.0, "coverage": 100.0,
           "gene_index": 1, "score": 50}
    assert clean_hits([hit], 90, 80)[0]["category"] == "Weak"


def test_saved_model_loads(model):
    assert model.meta["k"] == 21
    assert len(model.genes) == model.meta["genes"] > 1000
    assert len(model.gene_index) == model.meta["kmers"]


@pytest.mark.parametrize("strand", ["+", "-"])
def test_model_finds_hidden_gene(model, tet_a, background, strand):
    place = 80_000
    gene = tet_a if strand == "+" else reverse_complement(tet_a)
    genome = background[:place] + gene + background[place:]
    hits = clean_hits(model.kmer_engine.detect({"g": genome}, 90, 80), 90, 80)
    assert len(hits) == 1
    hit = hits[0]
    assert model.genes.iloc[hit["gene_index"]]["gene_name"] == "tet(A)"
    assert hit["strand"] == strand and abs(hit["start"] - 1 - place) <= 30
    assert hit["category"] == "Perfect"


def test_model_finds_mutated_gene(model, tet_a, background):
    rng = random.Random(3)
    letters = list(tet_a)
    for i in rng.sample(range(len(letters)), round(0.03 * len(letters))):
        letters[i] = rng.choice([b for b in "ACGT" if b != letters[i]])
    genome = background[:50_000] + "".join(letters) + background[50_000:]
    hits = clean_hits(model.kmer_engine.detect({"g": genome}, 90, 80), 90, 80)
    assert [model.genes.iloc[h["gene_index"]]["gene_name"] for h in hits] == ["tet(A)"]
    assert 96 <= hits[0]["identity"] <= 98


def test_random_dna_has_no_genes(model, background):
    assert model.kmer_engine.detect({"g": background}, 90, 80) == []
