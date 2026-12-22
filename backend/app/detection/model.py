"""The saved ResistoScan detection model.

The model is everything the engines need, prepared once from a CARD release:

    model/
      meta.json            CARD version, k, build date, counts
      genes.tsv.gz         acquired-gene references (CARD protein homolog model)
      variants.tsv.gz      genes checked for point mutations (CARD protein variant model)
      mutations.json       known single amino-acid changes per variant gene
      kmer_genes.npz       k-mer index of genes.tsv.gz
      kmer_variants.npz    k-mer index of variants.tsv.gz

Build it with `python -m scripts.build_model` and the backend loads it at startup in
about a second, instead of rebuilding the index every time.
"""
import io
import json
import re
import tarfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from Bio import SeqIO
from Bio.Seq import Seq

from .kmer import KmerEngine, KmerIndex

FORMAT = 1
GENE_COLUMNS = ["aro_id", "gene_name", "gene_family", "drug_class", "mechanism", "sequence"]
SINGLE = re.compile(r"([A-Z])(\d+)([A-Z])")                 # e.g. S84L


class ModelMissing(RuntimeError):
    pass


def read_card_archive(archive: Path):
    """Return (version, genes, variant genes, mutations) from a CARD data archive."""
    with tarfile.open(archive, "r:bz2") as tar:
        members = {Path(m.name).name: m for m in tar.getmembers() if m.isfile()}
        needed = ["aro_index.tsv", "card.json", "snps.txt",
                  "nucleotide_fasta_protein_homolog_model.fasta",
                  "nucleotide_fasta_protein_variant_model.fasta"]
        missing = [name for name in needed if name not in members]
        if missing:
            raise ValueError("Not a CARD data archive; missing " + ", ".join(missing))

        def text(name):
            return io.TextIOWrapper(tar.extractfile(members[name]), encoding="utf-8",
                                    errors="replace")

        index = pd.read_csv(text("aro_index.tsv"), sep="\t", dtype=str).fillna("")
        version = json.load(text("card.json")).get("_version", "unknown")
        snps = pd.read_csv(text("snps.txt"), sep="\t", dtype=str).fillna("")
        info = index.drop_duplicates("ARO Accession").set_index("ARO Accession")

        def genes(file_name):
            rows = []
            for record in SeqIO.parse(text(file_name), "fasta"):
                found = re.search(r"ARO:\d+", record.description)
                if not found or found.group() not in info.index:
                    continue
                row = info.loc[found.group()]
                rows.append({"aro_id": found.group(), "gene_name": row["ARO Name"],
                             "gene_family": row["AMR Gene Family"],
                             "drug_class": row["Drug Class"],
                             "mechanism": row["Resistance Mechanism"],
                             "sequence": str(record.seq).upper()})
            table = pd.DataFrame(rows, columns=GENE_COLUMNS)
            return table.drop_duplicates(["aro_id", "sequence"]).reset_index(drop=True)

        homolog = genes("nucleotide_fasta_protein_homolog_model.fasta")
        variant = genes("nucleotide_fasta_protein_variant_model.fasta")

    mutations = {}
    for _, row in snps.iterrows():
        change = row.get("Mutations", "").strip()
        if "variant" in row.get("Model Type", "") and SINGLE.fullmatch(change):
            aro = "ARO:" + row["Accession"].replace("ARO:", "")
            mutations.setdefault(aro, set()).add(change)
    return version, homolog, variant, {k: sorted(v) for k, v in mutations.items()}


class ResistanceModel:
    """CARD reference data plus the k-mer indexes, ready for detection."""

    def __init__(self, meta, genes, variants, mutations, gene_index, variant_index):
        self.meta = meta
        self.genes = genes
        self.variants = variants
        self.mutations = mutations
        self.gene_index = gene_index
        self.variant_index = variant_index
        for table in (self.genes, self.variants):
            table["sequence_length"] = table["sequence"].str.len()
        self.kmer_engine = KmerEngine(gene_index, self.genes)
        self.variant_engine = KmerEngine(variant_index, self.variants)

    @property
    def version(self) -> str:
        return self.meta["card_version"]

    # building and saving -------------------------------------------------
    @classmethod
    def build(cls, archive: Path, k: int = 21):
        version, genes, variants, mutations = read_card_archive(archive)
        meta = {"format": FORMAT, "card_version": version, "k": k,
                "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                "genes": len(genes), "variant_genes": len(variants),
                "mutations": sum(len(v) for v in mutations.values())}
        gene_index = KmerIndex.build(genes["sequence"].tolist(), k)
        variant_index = KmerIndex.build(variants["sequence"].tolist(), k)
        meta["kmers"] = len(gene_index)
        return cls(meta, genes, variants, mutations, gene_index, variant_index)

    def save(self, folder: Path):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        self.genes[GENE_COLUMNS].to_csv(folder / "genes.tsv.gz", sep="\t", index=False)
        self.variants[GENE_COLUMNS].to_csv(folder / "variants.tsv.gz", sep="\t", index=False)
        (folder / "mutations.json").write_text(json.dumps(self.mutations, indent=0))
        self.gene_index.save(folder / "kmer_genes.npz")
        self.variant_index.save(folder / "kmer_variants.npz")
        (folder / "meta.json").write_text(json.dumps(self.meta, indent=2))   # written last

    @classmethod
    def load(cls, folder: Path):
        folder = Path(folder)
        if not (folder / "meta.json").exists():
            raise ModelMissing(f"No model found in {folder}. Run: python -m scripts.build_model")
        meta = json.loads((folder / "meta.json").read_text())
        if meta.get("format") != FORMAT:
            raise ModelMissing("The saved model is from another version; rebuild it.")

        def table(name):
            return pd.read_csv(folder / name, sep="\t", dtype=str, keep_default_na=False)

        return cls(meta, table("genes.tsv.gz"), table("variants.tsv.gz"),
                   json.loads((folder / "mutations.json").read_text()),
                   KmerIndex.load(folder / "kmer_genes.npz"),
                   KmerIndex.load(folder / "kmer_variants.npz"))

    # point mutations -----------------------------------------------------
    def find_mutations(self, records: dict) -> list:
        """Known resistance point mutations (single amino-acid changes) in the input."""
        found = {}
        for hit in self.variant_engine.detect(records, 95, 80):   # 95 % = same species
            gene = self.variants.iloc[hit["gene_index"]]
            start = gene["sequence"].find(hit["ref_aln"].replace("-", ""))
            if start < 0:
                continue
            codons, position = {}, start                          # gene position -> bases
            for query_base, ref_base in zip(hit["query_aln"], hit["ref_aln"]):
                if ref_base != "-":
                    codons[position] = (query_base, ref_base)
                    position += 1
            for mutation in self.mutations.get(gene["aro_id"], ()):
                normal, number, changed = SINGLE.fullmatch(mutation).groups()
                places = [3 * (int(number) - 1) + i for i in range(3)]
                if not all(p in codons and codons[p][0] in "ACGT" for p in places):
                    continue
                ours = str(Seq("".join(codons[p][0] for p in places)).translate())
                card = str(Seq("".join(codons[p][1] for p in places)).translate())
                if ours == changed and card == normal:            # CARD copy is normal
                    found[hit["contig"], hit["start"], mutation] = {
                        "gene": gene["gene_name"], "aro": gene["aro_id"],
                        "mutation": mutation, "contig": hit["contig"],
                        "position": hit["start"], "drug_class": gene["drug_class"]}
        return list(found.values())
