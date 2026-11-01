import { useState } from "react";
import { AlertTriangle, Play } from "lucide-react";
import Plot, { BASE_LAYOUT, PLOT_CONFIG } from "../components/Plot";
import SpatialMap from "../components/SpatialMap";
import { Card, ErrorBox, Loading, Note, PageHeader, ProgressBar, StatusPill } from "../components/ui";
import { useApi } from "../hooks/useApi";
import { useJob } from "../hooks/useJob";
import { http } from "../services/api";

interface MmStatus { available: boolean; reason: string | null; unmatched_note: string; sample: string }
interface MmResult {
  job_id: string; n_spots: number;
  summary: { signature: string; modality: string; r_mean: number; r_sd: number; r2_mean: number }[];
  best_modality: Record<string, string>; fusion_beats_genes_only: Record<string, boolean>;
  signature_genes: Record<string, string[]>; n_molecular_features: number; n_image_features: number;
  cross_modal_correlation: { image_pcs: string[]; gene_pcs: string[]; r: number[][] };
  registration: { fullres_size: number[]; patch_px: number; gallery: { spot: number; png: string }[]; method: string };
  spot_diameter_px: number; method: string; limitations: string[]; runtime_s: number;
  spots: Record<string, number[]>;
}

const SIGS = ["tumour", "stroma", "immune"];
const MODS = ["image only", "genes only", "image + genes"];
const MOD_COLOUR: Record<string, string> = { "image only": "#94a3b8", "genes only": "#2a3754", "image + genes": "#be185d" };
const key = (m: string) => m.replace(/ /g, "_").replace("+", "and");

export default function Multimodal() {
  const status = useApi(() => http.get<MmStatus>("/api/multimodal/status").then((r) => r.data));
  const result = useApi(() => http.get<MmResult>("/api/multimodal/results/latest").then((r) => r.data));
  const run = useJob(() => result.refresh());
  const [sig, setSig] = useState("tumour");
  const none = result.error?.includes("No multimodal");

  return (
    <>
      <PageHeader title="Multimodal Integration"
                  subtitle="Image and genes from the SAME breast tissue section (10x Block A Section 1). Can the H&E patch of a spot predict its gene-signature score, and does adding genes help?" />
      {status.data && (
        <div className="mb-4 grid gap-3 lg:grid-cols-2">
          <div className={`flex items-start gap-2 rounded-lg border p-3 text-sm ${status.data.available ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-rose-200 bg-rose-50 text-rose-800"}`}>
            {status.data.available ? "Matched data available: full-resolution H&E (24,240 × 24,240 px) registered to every Visium spot by Space Ranger." : `Disabled: ${status.data.reason}`}
          </div>
          <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
            <AlertTriangle size={16} className="mt-0.5 shrink-0" /> {status.data.unmatched_note}
          </div>
        </div>
      )}
      <Card className="mb-4">
        <div className="flex flex-wrap items-center gap-4">
          <button onClick={() => run.start(() => http.post("/api/multimodal/train").then((r) => r.data))} disabled={run.running || !status.data?.available}
                  className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
            <Play size={15} /> {run.running ? "Running…" : result.data ? "Run again" : "Run multimodal analysis"}
          </button>
          <p className="text-sm text-slate-500">Extracts ResNet18 features from 3,798 spot patches (cached after the first run), then compares image only / genes only / both.</p>
          {run.job && <div className="w-72"><div className="flex justify-between text-xs"><span className="text-slate-500">{run.job.message}</span><StatusPill status={run.job.status} /></div><ProgressBar value={run.job.progress} /></div>}
        </div>
        {run.job?.error_message && <div className="mt-3"><ErrorBox message={run.job.error_message} /></div>}
      </Card>

      {result.loading && <Loading />}
      {none && !run.job && <Card><p className="text-sm text-slate-500">No result yet.</p></Card>}
      {result.data && <Results r={result.data} sig={sig} setSig={setSig} />}
    </>
  );
}

function Results({ r, sig, setSig }: { r: MmResult; sig: string; setSig: (s: string) => void }) {
  const s = r.spots;
  const common = { x: s.x, y: s.y, imageUrl: "/api/multimodal/image", imageSize: [2000, 2000] as [number, number], spotDiameter: r.spot_diameter_px, height: 380 };
  return (
    <>
      <Note>
        <b>Test:</b> the tissue is split into 5 regions; each model is trained on 4 regions and scored on the 5th (Pearson r between predicted and real signature).
        Image: {r.n_image_features} ResNet18 features · Genes: {r.n_molecular_features} variable genes <b>excluding every signature gene</b> · {r.method}
      </Note>
      <div className="mt-4 grid gap-4 xl:grid-cols-[1.2fr_1fr]">
        <Card title="How well each view predicts the signature (mean Pearson r ± sd over 5 regions)">
          <Plot data={MODS.map((m) => {
                  const rows = SIGS.map((g) => r.summary.find((x) => x.signature === g && x.modality === m)!);
                  return { type: "bar", name: m, x: SIGS, y: rows.map((x) => x.r_mean), error_y: { type: "data", array: rows.map((x) => x.r_sd) }, marker: { color: MOD_COLOUR[m] } };
                })}
                layout={{ ...BASE_LAYOUT, height: 320, barmode: "group", yaxis: { range: [0, 1], title: { text: "Pearson r" } }, legend: { orientation: "h", y: 1.12 } }}
                config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
        </Card>
        <Card title="Honest reading">
          <ul className="space-y-2 text-sm text-slate-600">
            {SIGS.map((g) => (
              <li key={g}><b className="text-ink-900">{g}:</b> best = <b>{r.best_modality[g]}</b>.{" "}
                {r.fusion_beats_genes_only[g] ? "Adding the image on top of genes improved the score by more than 0.01." : "Adding the image did not clearly improve on genes alone."}</li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-500">These are statistical associations on one section, not clinical findings. No claim of improvement is made unless the numbers show it.</p>
        </Card>
      </div>

      <Card title="Signature maps (each spot predicted while its region was held out)" className="mt-4"
            right={<div className="flex gap-1">{SIGS.map((g) => <button key={g} onClick={() => setSig(g)} className={`rounded-full px-3 py-1 text-xs ${sig === g ? "bg-ink-900 text-white" : "bg-slate-100 text-slate-600"}`}>{g}</button>)}</div>}>
        <div className="grid gap-3 lg:grid-cols-3">
          <div><div className="mb-1 text-xs font-semibold uppercase text-slate-500">Real {sig} signature (genes)</div><SpatialMap {...common} numeric={s[`true_${sig}`]} numericLabel="real" colorscale="Viridis" /></div>
          <div><div className="mb-1 text-xs font-semibold uppercase text-slate-500">Predicted from the image only</div><SpatialMap {...common} numeric={s[`pred_${sig}_${key("image only")}`]} numericLabel="predicted" colorscale="Viridis" /></div>
          <div><div className="mb-1 text-xs font-semibold uppercase text-slate-500">Predicted from image + genes</div><SpatialMap {...common} numeric={s[`pred_${sig}_${key("image + genes")}`]} numericLabel="predicted" colorscale="Viridis" /></div>
        </div>
        <p className="mt-2 text-xs text-slate-500">Signature genes for {sig}: {r.signature_genes[sig].join(", ")}.</p>
      </Card>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card title="Image feature map (image PC1)"><SpatialMap {...common} numeric={s.image_pc1} numericLabel="image PC1" colorscale="RdBu" /></Card>
        <Card title="Molecular feature map (gene PC1)"><SpatialMap {...common} numeric={s.gene_pc1} numericLabel="gene PC1" colorscale="RdBu" /></Card>
        <Card title="Cross-validation regions"><SpatialMap {...common} categorical={s.block.map((b) => `region ${b + 1}`)} /></Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[1fr_1.3fr]">
        <Card title="Cross-modal correlation (image PCs vs gene PCs)">
          <Plot data={[{ type: "heatmap", z: r.cross_modal_correlation.r, x: r.cross_modal_correlation.gene_pcs, y: r.cross_modal_correlation.image_pcs, colorscale: "RdBu", reversescale: true, zmin: -1, zmax: 1,
                         text: r.cross_modal_correlation.r.map((row) => row.map((v) => v.toFixed(2))) as unknown as string[], texttemplate: "%{text}" }]}
                layout={{ ...BASE_LAYOUT, height: 300, margin: { l: 80, r: 10, t: 10, b: 40 }, yaxis: { autorange: "reversed" } }}
                config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
        </Card>
        <Card title="Registration check: image patches at spot positions">
          <div className="grid grid-cols-4 gap-2">
            {r.registration.gallery.map((g) => (
              <figure key={g.spot}><img src={`data:image/png;base64,${g.png}`} className="w-full rounded" alt={`spot ${g.spot}`} />
                <figcaption className="text-center text-[10px] text-slate-500">spot {g.spot}</figcaption></figure>
            ))}
          </div>
          <p className="mt-2 text-xs text-slate-500">Yellow circle = Visium spot (55 µm) inside the {r.registration.patch_px} px patch. {r.registration.method}.</p>
        </Card>
      </div>

      <Card title="Limitations" className="mt-4">
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">{r.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
      </Card>
    </>
  );
}
