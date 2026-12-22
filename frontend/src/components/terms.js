// Short explanations shown when hovering over technical words.
export const TIPS = {
  Identity: "Share of aligned DNA letters that match the CARD gene exactly",
  Coverage: "Share of the CARD gene's length that was found in your sequence",
  Mechanism: "How the gene protects the bacterium from the antibiotic",
  Category: "Perfect = exact full copy · Strict = above your thresholds · Weak = below them",
  Strand: "Which of the two DNA strands carries the gene (+ or -)",
  ARO: "Antibiotic Resistance Ontology accession in CARD",
  Engine: "kmer = ResistoScan's own k-mer model · blast = NCBI BLAST+",
};

export const cleanClass = (name) => name.replace(/(?<!to) antibiotic$/, "");
export const shortGene = (name) => name.replace(/^[A-Z][a-z]+ [a-z]+ (?=\S+$)/, "");
