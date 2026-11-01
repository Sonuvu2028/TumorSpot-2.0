import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight, BarChart3, BrainCircuit, Database, Dna, FileText, Image as ImageIcon, Microscope, Target,
} from "lucide-react";
import Plot, { BASE_LAYOUT, PLOT_CONFIG } from "../components/Plot";
import SpatialMap from "../components/SpatialMap";
import { Card } from "../components/ui";
import { useApi } from "../hooks/useApi";
import { api, http } from "../services/api";
import type { HistoEvaluation, Job, SpotData, TsEvaluation } from "../types";

/** Requests that may 404 before a module has been run resolve to null instead of an error. */
const maybe = <T,>(p: Promise<T>) => p.catch(() => null);

interface MmLatest { summary: { signature: string; modality: string; r_mean: number }[] }

const JOB_LABEL: Record<string, { text: string; icon: typeof Dna }> = {
  spatial_analysis: { text: "Spatial analysis", icon: Dna },
  tumourspot_training: { text: "TumourSpot model trained", icon: Target },
  tumourspot_prediction: { text: "Tumour / stroma / immune map", icon: Target },
  histopathology_training: { text: "Histopathology model trained", icon: Microscope },
  histopathology_inference: { text: "Breast tissue image analysed", icon: ImageIcon },
  multimodal_integration: { text: "Image + gene comparison", icon: BrainCircuit },
  report_generation: { text: "Research report generated", icon: FileText },
};

const DATASET_LABEL: Record<string, string> = {
  wu2021_breast_visium: "Wu 2021 atlas",
  "10x_breast_block_a_s1": "10x Block A · Section 1",
  "10x_breast_block_a_s2": "10x Block A · Section 2",
  "10x_breast_ffpe": "10x FFPE breast",
  breakhis: "BreakHis",
};

function ago(iso: string): string {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return new Date(iso).toLocaleDateString();
}

/** Animates a number from 0 to its value when it first appears. */
function CountUp({ value, decimals = 0, suffix = "" }: { value: number; decimals?: number; suffix?: string }) {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    let raf = 0;
    const start = performance.now();
    const step = (t: number) => {
      const k = Math.min(1, (t - start) / 1100);
      setShown(value * (1 - Math.pow(1 - k, 3)));
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [value]);
  return <>{shown.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}{suffix}</>;
}

export default function Dashboard() {
  const overview = useApi(api.overview, 4000);
  const ts = useApi(() => maybe(api.tumourspot.latest()));
  const histo = useApi(() => maybe(api.histo.latest()));
  const mm = useApi(() => maybe(http.get<MmLatest>("/api/multimodal/results/latest").then((r) => r.data)));
  const spatial = useApi(() => maybe(api.spatial.results()));
  const latestSpatial = spatial.data?.[0] ?? null;

  const o = overview.data;
  const tsTumour = ts.data?.summary.find((s) => s.variant === ts.data!.chosen_variant && s.label === "tumour")?.auroc_mean as number | undefined;
  const running = o?.jobs_running ?? 0;

  return (
    <div className="space-y-6">
      {/* ---------------- hero ---------------- */}
      <section className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-ink-900 via-ink-800 to-brand-700 px-8 py-8 text-white shadow-lg">
        <div className="pointer-events-none absolute -right-16 -top-20 h-72 w-72 rounded-full bg-brand-500/30 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 left-1/3 h-64 w-64 rounded-full bg-sky-400/10 blur-3xl" />
        <div className="relative flex flex-wrap items-start justify-between gap-6">
          <div className="max-w-2xl">
            <div className="mb-2 inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-medium">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
              </span>
              {running ? `Live · ${running} analysis running` : "Live"}
            </div>
            <h1 className="text-3xl font-semibold tracking-tight">TumorSpot 2.0</h1>
            <p className="mt-2 text-sm leading-relaxed text-slate-200">
              From tissue images to molecular insights. One platform that maps <b>tumour, stroma and immune cells</b> in breast cancer
              tissue, reads microscope images, and checks how well images and genes agree.
            </p>
            <div className="mt-5 flex flex-wrap gap-3">
              <Link to="/tumourspot" className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-sm font-semibold text-ink-900 hover:bg-brand-50">
                Explore TumourSpot <ArrowRight size={15} />
              </Link>
              <Link to="/histopathology" className="inline-flex items-center gap-2 rounded-lg bg-white/10 px-4 py-2 text-sm font-semibold text-white ring-1 ring-white/30 hover:bg-white/20">
                Analyse an image
              </Link>
            </div>
          </div>
          <div className="grid min-w-[300px] flex-1 grid-cols-2 gap-3 lg:max-w-md">
            <HeroStat label="Tissue spots analysed" value={o ? <CountUp value={o.spatial_spots_analysed} /> : "–"} />
            <HeroStat label="Public breast datasets" value={o ? <CountUp value={o.datasets_available} /> : "–"} />
            <HeroStat label="Image accuracy (unseen patients)"
                      value={histo.data ? <CountUp value={histo.data.test_image_level.accuracy * 100} decimals={1} suffix="%" /> : "–"} />
            <HeroStat label="Tumour detection AUROC"
                      value={tsTumour !== undefined ? <CountUp value={tsTumour} decimals={2} /> : "–"} />
          </div>
        </div>
      </section>

      {/* ---------------- preview + scorecard ---------------- */}
      <div className="grid gap-6 xl:grid-cols-[1.25fr_1fr]">
        <Card title="Latest tissue map" right={latestSpatial && (
          <Link to={`/spatial?job=${latestSpatial.job_id}`} className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline">Open <ArrowRight size={12} /></Link>)}>
          {latestSpatial ? <TissuePreview jobId={latestSpatial.job_id} label={latestSpatial.sample_id} clusters={latestSpatial.metrics.n_clusters} spots={latestSpatial.metrics.n_spots} />
            : <p className="text-sm text-slate-500">Run a spatial analysis to see a tissue map here.</p>}
        </Card>
        <Card title="Model scorecard · measured on unseen data">
          <Scorecard ts={ts.data} histo={histo.data} />
        </Card>
      </div>

      {/* ---------------- modules ---------------- */}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <ModuleCard to="/tumourspot" icon={Target} title="TumourSpot"
                    stat={tsTumour !== undefined ? `AUROC ${tsTumour.toFixed(2)}` : "Not trained"} statLabel="tumour, unseen patients"
                    text="Tumour, stroma or immune cells in every tissue spot, checked against expert labels." />
        <ModuleCard to="/spatial" icon={Dna} title="Spatial transcriptomics"
                    stat={spatial.data ? `${spatial.data.length} samples` : "–"} statLabel="analysed"
                    text="Gene activity mapped onto the tissue: clusters, UMAP and neighbourhoods." />
        <ModuleCard to="/histopathology" icon={Microscope} title="Histopathology"
                    stat={histo.data ? `AUROC ${histo.data.test_image_level.roc_auc?.toFixed(2)}` : "Not trained"} statLabel="benign vs malignant"
                    text="Microscope image → benign or malignant, with a Grad-CAM heatmap." />
        <ModuleCard to="/multimodal" icon={BrainCircuit} title="Multimodal"
                    stat={mm.data ? `r ${Math.max(...mm.data.summary.filter((s) => s.modality === "genes only").map((s) => s.r_mean)).toFixed(2)}` : "Not run"}
                    statLabel="best gene-signature fit"
                    text="Image and genes from the same tissue slice, compared side by side." />
      </div>

      {/* ---------------- activity + quick links ---------------- */}
      <div className="grid gap-6 xl:grid-cols-[1.4fr_1fr]">
        <Card title="Recent activity">
          <Activity jobs={o?.recent_jobs ?? []} />
        </Card>
        <Card title="Platform at a glance">
          <div className="grid grid-cols-2 gap-3">
            <Glance to="/datasets" icon={Database} value={o ? `${o.datasets_available}` : "–"} label="datasets" />
            <Glance to="/models" icon={BarChart3} value={o ? `${o.trained_models}` : "–"} label="trained models" />
            <Glance to="/reports" icon={FileText} value={o ? `${o.reports}` : "–"} label="research reports" />
            <Glance to="/genes" icon={Dna} value={o ? o.max_genes_in_a_dataset.toLocaleString() : "–"} label="genes per sample (max)" />
          </div>
        </Card>
      </div>
    </div>
  );
}

function HeroStat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="rounded-xl bg-white/10 px-4 py-3 ring-1 ring-white/15 backdrop-blur">
      <div className="text-2xl font-semibold tabular-nums">{value}</div>
      <div className="mt-0.5 text-[11px] uppercase tracking-wide text-slate-300">{label}</div>
    </div>
  );
}

function TissuePreview({ jobId, label, clusters, spots }: { jobId: string; label: string; clusters: number; spots: number }) {
  const [s, setS] = useState<SpotData | null>(null);
  useEffect(() => { api.spatial.spots(jobId).then(setS).catch(() => setS(null)); }, [jobId]);
  if (!s) return <div className="h-[330px] animate-pulse rounded-lg bg-slate-100" />;
  return (
    <>
      <SpatialMap x={s.x} y={s.y} imageUrl={s.has_image ? api.spatial.imageUrl(jobId) : null} imageSize={s.image_size}
                  spotDiameter={s.spot_diameter_px} categorical={s.cluster.map((c) => `Cluster ${c}`)} height={330} spotScale={1.1} />
      <p className="mt-2 text-xs text-slate-500"><b className="text-ink-900">{DATASET_LABEL[label] ?? label}</b> · {spots.toLocaleString()} spots · {clusters} gene-expression clusters drawn on the H&E image</p>
    </>
  );
}

function Scorecard({ ts, histo }: { ts: TsEvaluation | null; histo: HistoEvaluation | null }) {
  const rows: { name: string; v: number; colour: string }[] = [];
  if (histo?.test_image_level.roc_auc) rows.push({ name: "Histopathology · benign vs malignant", v: histo.test_image_level.roc_auc, colour: "#be185d" });
  if (ts) {
    for (const [label, colour] of [["tumour", "#be123c"], ["stroma", "#d97706"], ["immune", "#1d4ed8"]] as const) {
      const r = ts.summary.find((s) => s.variant === ts.chosen_variant && s.label === label);
      if (r) rows.push({ name: `TumourSpot · ${label}`, v: r.auroc_mean as number, colour });
    }
  }
  if (!rows.length) return <p className="text-sm text-slate-500">Train a model to see its score here.</p>;
  return (
    <>
      <Plot data={[{ type: "bar", orientation: "h", y: rows.map((r) => r.name), x: rows.map((r) => r.v), marker: { color: rows.map((r) => r.colour) },
                     text: rows.map((r) => r.v.toFixed(2)), textposition: "outside", hovertemplate: "%{y}: AUROC %{x:.3f}<extra></extra>" }]}
            layout={{ ...BASE_LAYOUT, height: 300, margin: { l: 220, r: 30, t: 24, b: 40 }, xaxis: { range: [0, 1.15], title: { text: "AUROC" } },
                      yaxis: { autorange: "reversed" },
                      shapes: [{ type: "line", x0: 0.5, x1: 0.5, yref: "paper", y0: 0, y1: 1, line: { dash: "dash", color: "#94a3b8" } }],
                      annotations: [{ x: 0.5, yref: "paper", y: 1.0, yanchor: "bottom", text: "coin flip (0.5)", showarrow: false, font: { size: 10, color: "#64748b" } }] }}
            config={{ ...PLOT_CONFIG, displayModeBar: false }} style={{ width: "100%" }} useResizeHandler />
      <p className="text-xs text-slate-500">Every score comes from patients or tissue regions the model never saw during training.</p>
    </>
  );
}

function ModuleCard({ to, icon: Icon, title, stat, statLabel, text }: { to: string; icon: typeof Dna; title: string; stat: string; statLabel: string; text: string }) {
  return (
    <Link to={to} className="group flex flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:border-brand-500 hover:shadow-md">
      <div className="flex items-center justify-between">
        <div className="grid h-9 w-9 place-items-center rounded-lg bg-brand-50 text-brand-600"><Icon size={18} /></div>
        <ArrowRight size={16} className="text-slate-300 transition group-hover:translate-x-0.5 group-hover:text-brand-600" />
      </div>
      <div className="mt-3 font-semibold text-ink-900">{title}</div>
      <div className="mt-1 text-xl font-semibold text-brand-700">{stat}</div>
      <div className="text-[11px] uppercase tracking-wide text-slate-400">{statLabel}</div>
      <p className="mt-2 text-sm text-slate-500">{text}</p>
    </Link>
  );
}

function Activity({ jobs }: { jobs: Job[] }) {
  const shown = jobs.filter((j) => j.status !== "failed" && JOB_LABEL[j.analysis_type]).slice(0, 6);
  if (!shown.length) return <p className="text-sm text-slate-500">Activity will appear here as soon as an analysis runs.</p>;
  return (
    <ol className="relative space-y-4 border-l border-slate-200 pl-6">
      {shown.map((j) => {
        const meta = JOB_LABEL[j.analysis_type];
        const Icon = meta.icon;
        const sample = (j.parameters?.sample_id as string | undefined) ?? "";
        const where = [DATASET_LABEL[j.dataset_id ?? ""] ?? "", sample && sample !== j.dataset_id ? sample : ""].filter(Boolean).join(" · ");
        const active = j.status === "running" || j.status === "queued";
        return (
          <li key={j.job_id} className="relative">
            <span className={`absolute -left-[34px] grid h-7 w-7 place-items-center rounded-full ring-4 ring-white ${active ? "bg-sky-100 text-sky-700" : "bg-brand-50 text-brand-600"}`}>
              <Icon size={14} />
            </span>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="text-sm font-medium text-ink-900">{meta.text}</span>
              <span className="text-xs text-slate-400">{active ? "running now" : ago(j.completed_at ?? j.created_at)}</span>
            </div>
            {where && <div className="text-xs text-slate-500">{where}</div>}
            {active && <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-sky-500 transition-all" style={{ width: `${j.progress}%` }} /></div>}
          </li>
        );
      })}
    </ol>
  );
}

function Glance({ to, icon: Icon, value, label }: { to: string; icon: typeof Dna; value: string; label: string }) {
  return (
    <Link to={to} className="flex items-center gap-3 rounded-xl border border-slate-200 p-3 transition hover:border-brand-500">
      <div className="grid h-9 w-9 place-items-center rounded-lg bg-slate-100 text-ink-800"><Icon size={17} /></div>
      <div>
        <div className="text-lg font-semibold text-ink-900">{value}</div>
        <div className="text-[11px] uppercase tracking-wide text-slate-400">{label}</div>
      </div>
    </Link>
  );
}
