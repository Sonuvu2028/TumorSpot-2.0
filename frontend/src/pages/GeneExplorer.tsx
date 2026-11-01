import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Download, Search } from "lucide-react";
import Plot, { BASE_LAYOUT, CLUSTER_COLOURS, PLOT_CONFIG } from "../components/Plot";
import SpatialMap from "../components/SpatialMap";
import { Card, ErrorBox, Loading, PageHeader, StatCard } from "../components/ui";
import { useApi } from "../hooks/useApi";
import { api, errorText } from "../services/api";
import type { GeneExpression } from "../types";

const QUICK = ["OAZ1", "FRMD7", "SAMD11", "ERBB2", "ESR1", "PGR", "MKI67", "EPCAM", "PTPRC", "COL1A1"];

export default function GeneExplorer() {
  const [params, setParams] = useSearchParams();
  const results = useApi(api.spatial.results);
  const jobId = params.get("job") ?? results.data?.[0]?.job_id ?? null;
  const gene = params.get("gene") ?? "ERBB2";
  const [query, setQuery] = useState(gene);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [expr, setExpr] = useState<GeneExpression | null>(null);
  const [error, setError] = useState<string | null>(null);
  const spots = useApi(() => (jobId ? api.spatial.spots(jobId) : Promise.resolve(null)));

  useEffect(() => { spots.refresh(); }, [jobId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!jobId) return;
    setError(null);
    api.spatial.gene(jobId, gene).then(setExpr).catch((e) => { setExpr(null); setError(errorText(e)); });
  }, [jobId, gene]);

  useEffect(() => {
    if (!jobId || query.length < 2) { setSuggestions([]); return; }
    const t = window.setTimeout(() => api.spatial.genes(jobId, query).then(setSuggestions).catch(() => setSuggestions([])), 200);
    return () => window.clearTimeout(t);
  }, [jobId, query]);

  const choose = (g: string) => { setQuery(g); setParams({ ...(jobId ? { job: jobId } : {}), gene: g }); };
  const hover = useMemo(() => expr?.cluster.map((c) => `cluster ${c}`) ?? [], [expr]);

  if (results.data && results.data.length === 0) {
    return (<><PageHeader title="Gene Explorer" /><Card><p className="text-sm text-slate-600">Run a spatial analysis first on the <Link className="text-brand-700 underline" to="/spatial">Spatial Transcriptomics</Link> page.</p></Card></>);
  }

  return (
    <>
      <PageHeader title="Gene Explorer" subtitle="Search any gene and see where it is active on the breast tissue. Values are log-normalised expression (counts per 10,000, log1p)." />
      <div className="mb-4 grid gap-3 lg:grid-cols-[1fr_1.4fr]">
        <Card>
          <label className="text-xs font-medium text-slate-500">Analysis</label>
          <select value={jobId ?? ""} onChange={(e) => setParams({ job: e.target.value, gene })}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
            {results.data?.map((r) => <option key={r.job_id} value={r.job_id}>{r.sample_id} · {r.metrics.n_spots} spots · {new Date(r.created_at).toLocaleString()}</option>)}
          </select>
        </Card>
        <Card>
          <label className="text-xs font-medium text-slate-500">Gene</label>
          <div className="relative mt-1">
            <Search size={15} className="absolute left-3 top-2.5 text-slate-400" />
            <input value={query} onChange={(e) => setQuery(e.target.value.toUpperCase())} onKeyDown={(e) => e.key === "Enter" && choose(query)}
                   className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm" placeholder="Type a gene symbol, e.g. ERBB2" />
            {suggestions.length > 0 && query !== gene && (
              <ul className="absolute z-10 mt-1 max-h-60 w-full overflow-y-auto rounded-lg border border-slate-200 bg-white shadow-lg">
                {suggestions.map((g) => <li key={g}><button onClick={() => choose(g)} className="w-full px-3 py-1.5 text-left text-sm hover:bg-brand-50">{g}</button></li>)}
              </ul>
            )}
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {QUICK.map((g) => <button key={g} onClick={() => choose(g)} className={`rounded-full px-2.5 py-0.5 text-xs ${g === gene ? "bg-ink-900 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`}>{g}</button>)}
          </div>
        </Card>
      </div>

      {error && <ErrorBox message={error} />}
      {!expr && !error && <Loading />}
      {expr && spots.data && jobId && (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Gene" value={expr.gene} />
            <StatCard label="Spots where detected" value={`${expr.summary.pct_spots_detected.toFixed(1)}%`} />
            <StatCard label="Total raw counts" value={expr.summary.total_raw_counts.toLocaleString()} />
            <StatCard label="Mean log expression" value={expr.summary.mean.toFixed(3)} />
          </div>
          <div className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
            <Card title={`${expr.gene} on the tissue`} right={<a href={api.spatial.geneCsvUrl(jobId, expr.gene)} className="inline-flex items-center gap-1 text-xs text-brand-700 hover:underline"><Download size={12} /> CSV</a>}>
              <SpatialMap x={spots.data.x} y={spots.data.y} imageUrl={spots.data.has_image ? api.spatial.imageUrl(jobId) : null}
                          imageSize={spots.data.image_size} spotDiameter={spots.data.spot_diameter_px} numeric={expr.values}
                          numericLabel={`${expr.gene} log expr`} hoverExtra={hover} imageOpacity={0.55} />
            </Card>
            <div className="space-y-4">
              <Card title="Per cluster: mean expression">
                <Plot data={[{ type: "bar", x: expr.per_cluster.map((c) => `C${c.cluster}`), y: expr.per_cluster.map((c) => c.mean),
                               marker: { color: expr.per_cluster.map((_, i) => CLUSTER_COLOURS[i % CLUSTER_COLOURS.length]) } }]}
                      layout={{ ...BASE_LAYOUT, height: 250, yaxis: { title: { text: "mean log expression" } } }} config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
              </Card>
              <Card title="Per cluster: distribution">
                <Plot data={expr.per_cluster.map((c, i) => ({ type: "box", name: `C${c.cluster}`, y: expr.values.filter((_, j) => expr.cluster[j] === c.cluster),
                               marker: { color: CLUSTER_COLOURS[i % CLUSTER_COLOURS.length] }, boxpoints: false }))}
                      layout={{ ...BASE_LAYOUT, height: 260, showlegend: false }} config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
              </Card>
            </div>
          </div>
        </>
      )}
    </>
  );
}
