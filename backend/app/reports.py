"""CSV and PDF reports of a finished analysis."""
import csv
import io
import re
import threading
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")                                         # no screen on a server
import matplotlib.pyplot as plt  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import getSampleStyleSheet  # noqa: E402
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402

from . import config  # noqa: E402
from .database import Job  # noqa: E402
from .service import count_by, hits_of, primary  # noqa: E402

BLUE, INK, MUTED = "#1f6feb", "#1b1f24", "#5b6470"
PLOT_LOCK = threading.Lock()                                  # matplotlib is not thread-safe
COLUMNS = ["engine", "gene", "aro", "category", "identity", "coverage", "contig", "start",
           "end", "strand", "drug_class", "mechanism", "family"]


def short_name(gene: str) -> str:
    """'Escherichia coli acrA' -> 'acrA'."""
    return re.sub(r"^[A-Z][a-z]+ [a-z]+ (?=\S+$)", "", gene)[:22]


def export_csv(job: Job) -> str:
    output = io.StringIO()
    for line in (config.DISCLAIMER, config.CARD_CREDIT, f"CARD version {job.card_version}"):
        output.write(f"# {line}\n")
    writer = csv.DictWriter(output, COLUMNS, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for hit in hits_of(job.id):
        safe = {k: (f"'{v}" if isinstance(v, str) and len(v) > 1 and v[:1] in "=+-@" else v)
                for k, v in hit.items()}                      # stop spreadsheet formulas
        writer.writerow(safe)
    for m in job.mutations or []:
        output.write(f"# point mutation: {m['gene']} {m['mutation']} on {m['contig']}\n")
    return output.getvalue()


def _bar_chart(rows, title):
    rows = rows[:20][::-1]
    figure, axis = plt.subplots(figsize=(8, 0.9 + 0.3 * max(len(rows), 1)))
    labels = [re.sub(r"(?<!to) antibiotic$", "", r["name"]) for r in rows]
    bars = axis.barh(labels, [r["count"] for r in rows], color=BLUE, height=0.6)
    axis.bar_label(bars, padding=3, color=MUTED, fontsize=8)
    axis.set_title(title, loc="left", fontsize=11, fontweight="bold", color=INK)
    axis.xaxis.set_visible(False)
    for side in ("top", "right", "bottom"):
        axis.spines[side].set_visible(False)
    axis.tick_params(axis="y", length=0, labelsize=8)
    figure.tight_layout()
    return figure


def _genome_map(hits, contigs, max_contigs=6):
    strong = [h for h in primary(hits) if h["category"] != "Weak"]
    names = [n for n in contigs if any(h["contig"] == n for h in strong)][:max_contigs] or list(contigs)[:1]
    figure, axes = plt.subplots(len(names), 1, squeeze=False, figsize=(9, 2.3 * len(names)))
    for axis, name in zip(axes[:, 0], names):
        length = contigs[name]
        axis.plot([0, length], [0, 0], color="#c4cbd3", linewidth=5, solid_capstyle="round")
        last = {}
        for hit in sorted((h for h in strong if h["contig"] == name), key=lambda h: h["start"]):
            side = 1 if hit["strand"] == "+" else -1
            middle, label = (hit["start"] + hit["end"]) / 2, short_name(hit["gene"])
            width = 0.0125 * len(label) * length
            level = next((n for n in range(1, 6) if middle - width / 2 > last.get((side, n), -length)), 5)
            last[side, level] = middle + width / 2
            axis.plot([middle, middle], [0, side * level], color="#d5dae0", linewidth=0.8, zorder=0)
            axis.plot(middle, 0, "o", color=BLUE, markersize=7, markeredgecolor="white", zorder=2)
            axis.text(middle, side * level, label, ha="center", va="center", fontsize=7,
                      bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.8})
        axis.set(ylim=(-5.8, 5.8), xlim=(-0.06 * length, 1.06 * length), yticks=[])
        for side in ("top", "right", "left"):
            axis.spines[side].set_visible(False)
        axis.xaxis.set_major_formatter(
            lambda x, _, big=length > 1e6: f"{x / 1e6:g} Mb" if big else f"{x / 1e3:g} kb")
        axis.tick_params(axis="x", labelsize=7, colors=MUTED)
        axis.set_title(f"{name}  ({length:,} bases)", loc="left", fontsize=8)
    figure.suptitle("Genome map (+ strand above, - strand below)", x=0.01, ha="left",
                    fontsize=11, fontweight="bold")
    figure.tight_layout()
    return figure


def _picture(figure, width=480):
    data = io.BytesIO()
    figure.savefig(data, format="png", dpi=150)
    w, h = figure.get_size_inches()
    plt.close(figure)
    data.seek(0)
    height = width * h / w
    scale = min(1, 640 / height)
    return Image(data, width * scale, height * scale)


def _grid(rows, widths):
    style = getSampleStyleSheet()["BodyText"]
    style.fontSize, style.leading = 7.5, 9
    cells = [[Paragraph(escape(str(c)), style) for c in row] for row in rows]
    grid = Table(cells, colWidths=widths, repeatRows=1)
    grid.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dbe7fb")),
                              ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")),
                              ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return grid


def export_pdf(job: Job) -> bytes:
    hits = hits_of(job.id)
    styles = getSampleStyleSheet()
    text, heading = styles["BodyText"], styles["Heading2"]
    times = ", ".join(f"{k}: {v} s" for k, v in (job.run_times or {}).items())
    story = [Paragraph("ResistoScan report", styles["Title"]),
             Paragraph(f"<b>{config.DISCLAIMER}</b>", text),
             Paragraph(f"{config.CARD_CREDIT} CARD version {job.card_version}.", text),
             Paragraph("Input and settings", heading),
             _grid([["Item", "Value"], ["File", job.file_name], ["Contigs", len(job.contigs)],
                    ["Total length", f"{job.seq_length:,} bases"], ["GC content", f"{job.gc_content} %"],
                    ["Engine", job.engine],
                    ["Thresholds", f"identity {job.identity_min} %, coverage {job.coverage_min} %"],
                    ["Run time", times], ["Finished", str(job.finished_at)]], [120, 360]),
             Paragraph("Likely resistance by antibiotic class", heading)]
    classes = count_by(hits, "drug_class")
    if not classes:
        story.append(Paragraph("No acquired resistance genes were found.", text))
    else:
        story.append(_grid([["Antibiotic class", "Genes", "Found"]]
                           + [[c["name"], c["count"], ", ".join(c["genes"])] for c in classes],
                           [150, 40, 290]))
    if job.mutations:
        story += [Paragraph("Resistance point mutations", heading),
                  _grid([["Gene", "Mutation", "Contig", "Drug class"]]
                        + [[m["gene"], m["mutation"], m["contig"], m["drug_class"]] for m in job.mutations],
                        [110, 60, 110, 200])]
    if hits:
        cols = ["engine", "gene", "aro", "category", "identity", "coverage", "contig", "start", "end", "strand"]
        story += [Paragraph("Detected genes", heading),
                  _grid([cols] + [[h[c] for c in cols] for h in hits],
                        [36, 80, 70, 42, 42, 46, 62, 46, 46, 36])]
        with PLOT_LOCK:
            story += [Paragraph("Charts", heading),
                      _picture(_bar_chart(classes, "Genes by drug class")),
                      _picture(_bar_chart(count_by(hits, "mechanism"), "Genes by mechanism")),
                      _picture(_genome_map(hits, job.contigs))]
    story += [Spacer(1, 10), Paragraph(config.DISCLAIMER, text)]
    output = io.BytesIO()
    SimpleDocTemplate(output, pagesize=A4, title="ResistoScan report", leftMargin=45,
                      rightMargin=45, topMargin=40, bottomMargin=40).build(story)
    return output.getvalue()
