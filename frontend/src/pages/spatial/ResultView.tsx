import { useMemo, useState } from "react";
import { Download } from "lucide-react";
import Plot, { BASE_LAYOUT, CLUSTER_COLOURS, PLOT_CONFIG, ramp } from "../../components/Plot";
import SpatialMap from "../../components/SpatialMap";
import { Card, ErrorBox, Loading, Note, StatCard, Tabs } from "../../components/ui";
import { useApi } from "../../hooks/useApi";
import { api } from "../../services/api";
import type { QcData, SpatialResult, SpotData } from "../../types";

type TabKey = "summary" | "qc" | "embedding" | "tissue" | "nhood" | "genes" | "labels";

export default function ResultView({ jobId }: { jobId: string }) {
  const res = useApi(() => api.spatial.result(jobId));
  const spots = useApi(() => api.spatial.spots(jobId));
  const [tab, setTab] = useState<TabKey>("tissue");

  if (res.error) return <ErrorBox message={res.error} />;
  if (!res.data || !spots.data) return <Loading text="Loading results…" />;
  const r = res.data, s = spots.data;
  const tabs: { key: TabKey; label: string }[] = [
    { key: "tissue", label: "Tissue map" }, { key: "summary", label: "Summary" }, { key: "qc", label: "Quality control" },
    { key: "embedding", label: "PCA & UMAP" }, { key: "nhood", label: "Neighbourhoods" }, { key: "genes", label: "Top genes" },
    ...(r.label_agreement ? [{ key: "labels" as TabKey, label: "Clusters vs expert labels" }] : []),
  ];

  return (
    <div>
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Spots after QC" value={r.qc.spots_after.toLocaleString()} hint={`of ${r.qc.spots_before.toLocaleString()} in tissue`} />
        <StatCard label="Genes after QC" value={r.qc.genes_after.toLocaleString()} hint={`${r.n_hvg} variable genes used`} />
        <StatCard label="Leiden clusters" value={r.clusters.length} hint={`resolution ${r.parameters.resolution}`} />
        <StatCard label="Clusters vs experts" value={r.label_agreement ? `ARI ${r.label_agreement.ari.toFixed(2)}` : "—"}
                  hint={r.label_agreement ? `NMI ${r.label_agreement.nmi.toFixed(2)} · ${r.label_agreement.spots_compared} spots` : "No expert labels for this sample"} />
      </div>
      <Tabs tabs={tabs} value={tab} onChange={setTab} />
      {tab === "summary" && <Summary r={r} />}
      {tab === "qc" && <QcTab jobId={jobId} />}
      {tab === "embedding" && <Embedding r={r} s={s} />}
      {tab === "tissue" && <Tissue jobId={jobId} s={s} />}
      {tab === "nhood" && <Nhood r={r} />}
      {tab === "genes" && <TopGenes r={r} jobId={jobId} />}
      {tab === "labels" && r.label_agreement && <Labels r={r} />}
    </div>
  );
}

function Summary({ r }: { r: SpatialResult }) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Validation (FR-7)">
        <table className="w-full text-sm"><tbody className="divide-y divide-slate-100">
          {Object.entries(r.validation).filter(([k]) => k !== "problems").map(([k, v]) => (
            <tr key={k}><td className="py-1.5 text-slate-500">{k.replaceAll("_", " ")}</td><td className="py-1.5 text-right font-mono text-xs">{String(v)}</td></tr>
          ))}
        </tbody></table>
        {r.validation.problems.length > 0 && <div className="mt-3"><ErrorBox message={r.validation.problems.join(" ")} /></div>}
      </Card>
      <Card title="Parameters & reproducibility">
        <table className="w-full text-sm"><tbody className="divide-y divide-slate-100">
          {Object.entries(r.parameters).map(([k, v]) => (
            <tr key={k}><td className="py-1.5 text-slate-500">{k}</td><td className="py-1.5 text-right font-mono text-xs">{v}</td></tr>
          ))}
          <tr><td className="py-1.5 text-slate-500">run time</td><td className="py-1.5 text-right font-mono text-xs">{r.timings.total_s?.toFixed(1)} s</td></tr>
          <tr><td className="py-1.5 text-slate-500">job id</td><td className="py-1.5 text-right font-mono text-xs">{r.job_id}</td></tr>
        </tbody></table>
      </Card>
      <Card title="Downloads" className="lg:col-span-2">
        <div className="flex flex-wrap gap-2">
          {[["spots_csv", "Clusters + coordinates (CSV)"], ["markers_csv", "Cluster marker genes (CSV)"], ["abundance_csv", "Most abundant genes (CSV)"], ["h5ad", "Processed AnnData (.h5ad)"]].map(([k, label]) => (
            <a key={k} href={api.spatial.exportUrl(r.job_id, k)} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-sm hover:border-brand-500 hover:text-brand-700">
              <Download size={14} /> {label}
            </a>
          ))}
        </div>
      </Card>
    </div>
  );
}

function QcTab({ jobId }: { jobId: string }) {
  const qc = useApi(() => api.spatial.qc(jobId));
  if (!qc.data) return <Loading />;
  const q: QcData = qc.data;
  const hist = (vals: number[], name: string, line?: number, upper = false) => (
    <Plot
      data={[{ type: "histogram", x: vals, nbinsx: 60, marker: { color: "#2a3754" }, name }]}
      layout={{ ...BASE_LAYOUT, height: 260, xaxis: { title: { text: name } }, yaxis: { title: { text: "spots" } },
        shapes: line !== undefined ? [{ type: "line", x0: line, x1: line, yref: "paper", y0: 0, y1: 1, line: { color: "#be185d", width: 2, dash: "dash" } }] : [],
        annotations: line !== undefined ? [{ x: line, yref: "paper", y: 1, text: upper ? "max" : "min", showarrow: false, font: { color: "#be185d" }, xanchor: "left" }] : [] }}
      config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
  );
  const failed = q.qc_pass.filter((v) => !v).length;
  return (
    <div className="space-y-4">
      <Note>Dashed pink lines are the QC thresholds. <b>{failed}</b> of {q.qc_pass.length} spots failed QC and were removed before analysis. Raw counts are kept unchanged in the saved file.</Note>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Total counts per spot">{hist(q.total_counts, "total counts", q.thresholds.min_counts)}</Card>
        <Card title="Genes detected per spot">{hist(q.n_genes, "genes detected", q.thresholds.min_genes)}</Card>
        <Card title="Mitochondrial %">{hist(q.pct_mt, "% mitochondrial counts", q.thresholds.max_pct_mt, true)}</Card>
      </div>
    </div>
  );
}

function Embedding({ r, s }: { r: SpatialResult; s: SpotData }) {
  const cats = r.clusters.map((c) => c.cluster);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="PCA: explained variance">
        <Plot data={[{ type: "bar", x: r.pca_variance_ratio.map((_, i) => i + 1), y: r.pca_variance_ratio.map((v) => v * 100), marker: { color: "#be185d" } }]}
              layout={{ ...BASE_LAYOUT, height: 420, xaxis: { title: { text: "principal component" } }, yaxis: { title: { text: "% variance explained" } } }}
              config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
      </Card>
      <Card title="UMAP coloured by Leiden cluster">
        <Plot data={cats.map((c, i) => {
                const idx = s.cluster.flatMap((v, j) => (v === c ? [j] : []));
                return { type: "scattergl", mode: "markers", name: `Cluster ${c}`, x: idx.map((j) => s.umap1[j]), y: idx.map((j) => s.umap2[j]),
                         marker: { size: 4, color: CLUSTER_COLOURS[i % CLUSTER_COLOURS.length] } };
              })}
              layout={{ ...BASE_LAYOUT, height: 420, xaxis: { title: { text: "UMAP 1" } }, yaxis: { title: { text: "UMAP 2" } } }}
              config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
      </Card>
    </div>
  );
}

function Tissue({ jobId, s }: { jobId: string; s: SpotData }) {
  const layers = ["Leiden clusters", ...(s.expert_label ? ["Expert labels"] : []), "Total counts", "Genes detected", "Mitochondrial %"];
  const [layer, setLayer] = useState(layers[0]);
  const [opacity, setOpacity] = useState(1);
  const hover = useMemo(() => s.cluster.map((c, i) => `cluster ${c} · ${s.total_counts[i]} counts${s.expert_label ? ` · ${s.expert_label[i]}` : ""}`), [s]);
  const numeric = layer === "Total counts" ? s.total_counts : layer === "Genes detected" ? s.n_genes : layer === "Mitochondrial %" ? s.pct_mt : undefined;
  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center gap-3">
        {layers.map((l) => (
          <button key={l} onClick={() => setLayer(l)}
                  className={`rounded-full px-3 py-1 text-xs font-medium ${layer === l ? "bg-ink-900 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`}>{l}</button>
        ))}
        <label className="ml-auto flex items-center gap-2 text-xs text-slate-500">H&E brightness
          <input type="range" min={0.2} max={1} step={0.05} value={opacity} onChange={(e) => setOpacity(Number(e.target.value))} />
        </label>
      </div>
      <SpatialMap x={s.x} y={s.y} imageUrl={s.has_image ? api.spatial.imageUrl(jobId) : null} imageSize={s.image_size}
                  spotDiameter={s.spot_diameter_px} hoverExtra={hover} imageOpacity={opacity}
                  categorical={layer === "Leiden clusters" ? s.cluster.map((c) => `Cluster ${c}`) : layer === "Expert labels" ? s.expert_label : undefined}
                  numeric={numeric} numericLabel={layer} colorscale="Viridis" />
      <p className="mt-2 text-xs text-slate-500">Scroll to zoom, drag to move, click legend entries to hide groups. Expert labels come from the dataset authors' pathology annotation; clusters come from genes only.</p>
    </Card>
  );
}

function Nhood({ r }: { r: SpatialResult }) {
  const labels = r.nhood.clusters.map((c) => `C${c}`);
  const lim = Math.max(...r.nhood.zscore.flat().map(Math.abs), 1);
  return (
    <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
      <Card title="Neighbourhood enrichment (z-scores)">
        <Plot data={[{ type: "heatmap", z: r.nhood.zscore, x: labels, y: labels, colorscale: "RdBu", reversescale: true, zmin: -lim, zmax: lim,
                       text: r.nhood.zscore.map((row) => row.map((v) => v.toFixed(0))) as unknown as string[], texttemplate: "%{text}", hovertemplate: "%{y} next to %{x}: z = %{z:.1f}<extra></extra>" }]}
              layout={{ ...BASE_LAYOUT, height: 460, yaxis: { autorange: "reversed" } }} config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
      </Card>
      <div className="space-y-4">
        <Card title="How to read it">
          <p className="text-sm text-slate-600"><b className="text-rose-700">Red</b>: these two clusters touch more often than chance. <b className="text-blue-700">Blue</b>: they avoid each other. The diagonal shows how compact each cluster is on the tissue.</p>
          <p className="mt-3 text-xs text-slate-500"><b>Graph:</b> {r.nhood.graph}</p>
          <p className="mt-1 text-xs text-slate-500"><b>Null model:</b> {r.nhood.null_model}</p>
        </Card>
        <Card title="Cluster sizes">
          <Plot data={[{ type: "bar", x: r.clusters.map((c) => `C${c.cluster}`), y: r.clusters.map((c) => c.spots), marker: { color: r.clusters.map((_, i) => CLUSTER_COLOURS[i % CLUSTER_COLOURS.length]) } }]}
                layout={{ ...BASE_LAYOUT, height: 220, yaxis: { title: { text: "spots" } } }} config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
        </Card>
      </div>
    </div>
  );
}

function TopGenes({ r, jobId }: { r: SpatialResult; jobId: string }) {
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Card title="Most abundant genes (raw counts)" right={<a className="text-xs text-brand-700 hover:underline" href={api.spatial.exportUrl(jobId, "abundance_csv")}>CSV</a>}>
        <p className="mb-2 text-xs text-slate-500">{r.abundance_rule} High abundance does not mean a gene is cancer-specific or a biomarker.</p>
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase text-slate-400"><tr><th>#</th><th>Gene</th><th className="text-right">Raw counts</th><th className="text-right">% of all counts</th><th className="text-right">% spots</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {r.abundance_top20.map((a) => (
              <tr key={a.gene}><td className="py-1 text-slate-400">{a.rank}</td><td className="py-1 font-medium">{a.gene}</td>
                <td className="py-1 text-right font-mono text-xs">{a.total_counts.toLocaleString()}</td>
                <td className="py-1 text-right font-mono text-xs">{a.share_of_all_counts_pct.toFixed(2)}</td>
                <td className="py-1 text-right font-mono text-xs">{a.spots_detected_pct.toFixed(0)}</td></tr>
            ))}
          </tbody>
        </table>
      </Card>
      <div className="space-y-4">
        <Card title="Genes of interest (team notebook + breast genes)">
          <table className="w-full text-sm"><tbody className="divide-y divide-slate-100">
            {r.genes_of_interest.map((g) => (
              <tr key={g.gene}><td className="py-1.5 font-medium">{g.gene}</td>
                <td className="py-1.5 text-right text-xs text-slate-600">{g.present ? `rank ${g.rank} · ${g.total_counts?.toLocaleString()} counts · in ${g.spots_detected_pct?.toFixed(0)}% of spots` : g.note}</td></tr>
            ))}
          </tbody></table>
        </Card>
        <Card title="Top genes per cluster" right={<a className="text-xs text-brand-700 hover:underline" href={api.spatial.exportUrl(jobId, "markers_csv")}>CSV</a>}>
          <p className="mb-2 text-xs text-slate-500">{r.marker_method}. These describe clusters; they are not validated biomarkers.</p>
          <div className="max-h-80 overflow-y-auto text-sm">
            {Object.entries(r.cluster_markers).map(([c, genes]) => (
              <div key={c} className="border-b border-slate-100 py-1.5"><span className="mr-2 font-semibold">C{c}</span>
                <span className="text-slate-600">{genes.slice(0, 8).map((g) => g.gene).join(", ")}</span></div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}

function Labels({ r }: { r: SpatialResult }) {
  const la = r.label_agreement!;
  const labels = Object.keys(la.crosstab);
  const clusters = Array.from(new Set(labels.flatMap((l) => Object.keys(la.crosstab[l])))).sort((a, b) => Number(a) - Number(b));
  const z = clusters.map((c) => {
    const row = labels.map((l) => la.crosstab[l][c] ?? 0);
    const tot = row.reduce((a, b) => a + b, 0) || 1;
    return row.map((v) => (100 * v) / tot);
  });
  return (
    <div className="space-y-4">
      <Note>{la.note} <b>ARI {la.ari.toFixed(2)}</b> (0 = no better than chance, 1 = identical) · <b>NMI {la.nmi.toFixed(2)}</b>.</Note>
      <Card title="Where each cluster's spots fall among the expert labels (% of cluster)">
        <Plot data={[{ type: "heatmap", z, x: labels, y: clusters.map((c) => `C${c}`), colorscale: ramp("#6d28d9", "#ffffff"),
                       text: z.map((row) => row.map((v) => v.toFixed(0))) as unknown as string[], texttemplate: "%{text}", hovertemplate: "C%{y} → %{x}: %{z:.0f}%<extra></extra>" }]}
              layout={{ ...BASE_LAYOUT, height: 140 + 34 * clusters.length, margin: { l: 50, r: 20, t: 10, b: 160 }, xaxis: { tickangle: -30 }, yaxis: { autorange: "reversed" } }}
              config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
      </Card>
    </div>
  );
}
