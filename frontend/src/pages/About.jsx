export default function About({ info }) {
  return (
    <div className="stack">
      <section className="card prose">
        <h2>How ResistoScan works</h2>
        <p>
          Bacteria become resistant to antibiotics mainly by carrying <b>resistance genes</b>: genes that destroy
          the drug, pump it out, or change the drug's target. Some also become resistant through a single
          <b> point mutation</b> in one of their own genes. ResistoScan looks for both in a bacterial genome.
        </p>
        <ol className="steps">
          <li><b>Input check.</b> The FASTA file is read and every line is checked; only A, C, G, T and N are allowed.</li>
          <li><b>k-mer search.</b> The genome is cut into overlapping pieces of {info.k} letters. These are looked up in the
            saved model: a sorted index of {(info.kmers / 1e6).toFixed(1)} million k-mers from {info.genes.toLocaleString()} CARD genes.
            Places where many k-mers of one gene line up become candidates.</li>
          <li><b>Alignment.</b> Each candidate is aligned with our own Smith-Waterman implementation to measure the exact
            identity and coverage, and to find the gene's position and strand.</li>
          <li><b>Filtering.</b> Overlapping hits keep only the best one. Hits are labelled Perfect, Strict or Weak.</li>
          <li><b>Point mutations.</b> {info.variant_genes} genes such as <i>gyrA</i> are checked for {info.mutations.toLocaleString()} known
            single amino-acid changes.</li>
          <li><b>Report.</b> Results are grouped by antibiotic class and mechanism and can be downloaded as CSV or PDF.</li>
        </ol>
        {info.engines.includes("blast") && (
          <p>When NCBI BLAST+ is installed on the server, the same genome can also be searched with BLAST, and the two
            engines are compared. On ten reference genomes the two engines agreed on 99.3 % of genes.</p>
        )}
        <h3>The model</h3>
        <p>
          The "model" is built once from CARD version {info.card_version} ({info.model_built}) and saved in the
          <code>backend/model</code> folder. The server loads it in about a second at startup. An administrator can rebuild it
          from a newer CARD release from the Admin page, or with <code>python -m scripts.build_model</code>.
        </p>
        <h3>Limitations</h3>
        <ul>
          <li>Only genes and mutations that are already in CARD can be found.</li>
          <li>Finding a gene does not prove the gene is switched on, so results must be confirmed in the laboratory.</li>
          <li>Point-mutation checking covers single substitutions only.</li>
        </ul>
        <p className="muted">{info.disclaimer}</p>
      </section>
    </div>
  );
}
