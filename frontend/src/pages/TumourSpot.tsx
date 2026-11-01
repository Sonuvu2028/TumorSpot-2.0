import { useEffect, useMemo, useState } from "react";
import { Download, Play } from "lucide-react";
import Plot, { BASE_LAYOUT, PLOT_CONFIG, ramp } from "../components/Plot";
import SpatialMap from "../components/SpatialMap";
import { Card, ErrorBox, Loading, Note, PageHeader, ProgressBar, StatCard, StatusPill } from "../components/ui";
import { useApi } from "../hooks/useApi";
import { useJob } from "../hooks/useJob";
import { api } from "../services/api";
import type { TsEvaluation, TsLabel, TsPrediction, TsSpots } from "../types";

const LABELS: TsLabel[] = ["tumour", "stroma", "immune"];
const LABEL_COLOUR: Record<TsLabel, string> = { tumour: "#be123c", stroma: "#d97706", immune: "#2563eb" };
const SCALE: Record<TsLabel, [number, string][]> = { tumour: ramp("#be123c"), stroma: ramp("#d97706"), immune: ramp("#1d4ed8") };
const VARIANT_COLOUR: Record<string, string> = { markers: "#94a3b8", genes: "#64748b", "genes+neighbours": "#be185d" };
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);
const fmt = (v: number | null | undefined, d = 2) => (v === null || v === undefined || Number.isNaN(v) ? "n/a" : v.toFixed(d));

export default function TumourSpot() {
  const evaluation = useApi(api.tumourspot.latest);
  const train = useJob(() => evaluation.refresh());
  const noModel = evaluation.error?.includes("No TumourSpot model");

  return (
    <>
      <PageHeader title="TumourSpot"
                  subtitle="For every tissue spot: does it contain tumour, stroma or immune cells? The model learns from gene activity and is checked against the pathology labels of Wu et al. 2021, always on a patient it has never seen." />
      <div className="mb-5 grid gap-4 lg:grid-cols-[1fr_320px]">
        <Note>
          <b>How the test works (leave-one-patient-out):</b> train on 5 patients, test on the 6th, and repeat for every patient.
          The scores below are from the held-out patient each time, so they show how the tool would do on a <b>new patient</b>.
          AUROC: 0.5 = coin flip, 1.0 = perfect.
        </Note>
        <Card>
          <button onClick={() => train.start(api.tumourspot.train)} disabled={train.running}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50">
            <Play size={16} /> {train.running ? "Training…" : evaluation.data ? "Re-train & re-evaluate" : "Train & evaluate"}
          </button>
          {train.job && (
            <div className="mt-3 space-y-1.5">
              <div className="flex items-center justify-between text-xs"><span className="text-slate-500">{train.job.message}</span><StatusPill status={train.job.status} /></div>
              <ProgressBar value={train.job.progress} />
              {train.job.error_message && <ErrorBox message={train.job.error_message} />}
            </div>
          )}
          {train.error && <div className="mt-2"><ErrorBox message={train.error} /></div>}
        </Card>
      </div>

      {evaluation.loading && <Loading />}
      {noModel && !train.job && <Card><p className="text-sm text-slate-500">No model yet. Press <b>Train & evaluate</b> (takes about 2 minutes).</p></Card>}
      {evaluation.error && !noModel && <ErrorBox message={evaluation.error} />}
      {evaluation.data && (
        <>
          <EvaluationView ev={evaluation.data} />
          <PredictPanel />
        </>
      )}
    </>
  );
}

function EvaluationView({ ev }: { ev: TsEvaluation }) {
  const chosen = ev.summary.filter((s) => s.variant === ev.chosen_variant);
  const variants = Array.from(new Set(ev.summary.map((s) => s.variant)));
  const rows = ev.per_patient.filter((r) => r.variant === ev.chosen_variant);
  return (
    <>
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {LABELS.map((l) => {
          const s = chosen.find((c) => c.label === l);
          return <StatCard key={l} label={`${cap(l)} · mean AUROC`} value={fmt(s?.auroc_mean as number)}
                           hint={`± ${fmt(s?.auroc_std as number)} across 6 unseen patients`} />;
        })}
        <StatCard label="Model used" value={ev.chosen_variant} hint={`${ev.n_panel_genes_final} genes · ${Math.round(ev.runtime_s)} s to train`} />
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="AUROC on unseen patients: three model variants">
          <Plot data={variants.map((v) => {
                  const s = LABELS.map((l) => ev.summary.find((x) => x.variant === v && x.label === l));
                  return { type: "bar", name: v, x: LABELS.map(cap), y: s.map((x) => x?.auroc_mean as number),
                           error_y: { type: "data", array: s.map((x) => x?.auroc_std as number) }, marker: { color: VARIANT_COLOUR[v] } };
                })}
                layout={{ ...BASE_LAYOUT, height: 320, barmode: "group", yaxis: { range: [0, 1], title: { text: "AUROC (mean ± sd)" } },
                          shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 0.5, y1: 0.5, line: { dash: "dash", color: "#64748b" } }],
                          annotations: [{ xref: "paper", x: 1, y: 0.5, text: "chance", showarrow: false, xanchor: "right", yanchor: "bottom", font: { size: 11, color: "#64748b" } }],
                          legend: { orientation: "h", y: 1.12 } }}
                config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
          <p className="text-xs text-slate-500">Chosen: <b>{ev.chosen_variant}</b>, the {ev.chosen_rule}.</p>
        </Card>
        <Card title={`Per patient (${ev.chosen_variant})`}>
          <div className="max-h-[360px] overflow-y-auto">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-white text-left text-xs uppercase text-slate-400">
                <tr><th className="py-1">Patient</th><th>Type</th><th>Label</th><th className="text-right">AUROC</th><th className="text-right">F1</th><th className="text-right">Yes / No spots</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={`${r.patient}-${r.label}`}>
                    <td className="py-1 font-mono text-xs">{r.patient}</td><td className="text-xs">{r.subtype}</td>
                    <td><span className="font-medium" style={{ color: LABEL_COLOUR[r.label] }}>{r.label}</span></td>
                    <td className={`text-right font-mono text-xs ${r.auroc !== null && r.auroc < 0.5 ? "text-rose-600" : ""}`}>{fmt(r.auroc)}</td>
                    <td className="text-right font-mono text-xs">{fmt(r.f1)}</td>
                    <td className="text-right font-mono text-xs">{r.n_positive} / {r.n_negative}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-xs text-slate-500">"n/a": the patient has only one kind of spot for that label, so AUROC cannot be computed. Red: worse than chance for that patient.</p>
        </Card>
      </div>

      <HeldOut ev={ev} />

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card title="What the final model relies on (largest positive weights)">
          <div className="grid gap-3 md:grid-cols-3">
            {LABELS.map((l) => (
              <div key={l}>
                <div className="mb-1 text-sm font-semibold" style={{ color: LABEL_COLOUR[l] }}>{cap(l)}</div>
                <ol className="space-y-0.5 text-xs text-slate-600">
                  {ev.top_features[l].slice(0, 10).map((f) => <li key={f.feature}>{f.feature} <span className="text-slate-400">({f.weight.toFixed(2)})</span></li>)}
                </ol>
              </div>
            ))}
          </div>
          <p className="mt-3 text-xs text-slate-500">{ev.model}. Weights describe the model, not proven biology.
            If non-coding or mitochondrial-like genes (e.g. MTRNR2L*, RMRP, AL-numbered genes) rank high, the model is partly using
            technical differences between patients, one reason the scores stay modest.</p>
        </Card>
        <Card title="How expert labels become yes / no answers">
          <ul className="space-y-1.5 text-sm text-slate-600">
            {Object.entries(ev.annotation_rules).map(([k, v]) => <li key={k}><b className="text-ink-900">{cap(k)}:</b> {v}</li>)}
          </ul>
          <p className="mt-3 text-xs text-slate-500">Source: per-spot pathological annotation in Wu et al., Nature Genetics 2021 (Zenodo 4739739). Labels describe regions, so neighbouring spots share a label: this label noise limits any model.</p>
        </Card>
      </div>
    </>
  );
}

function HeldOut({ ev }: { ev: TsEvaluation }) {
  const patients = Object.keys(ev.patients);
  const [pid, setPid] = useState(patients[0]);
  const [label, setLabel] = useState<TsLabel>("tumour");
  const [spots, setSpots] = useState<TsSpots | null>(null);
  useEffect(() => { setSpots(null); api.tumourspot.patient(ev.job_id, pid).then(setSpots); }, [ev.job_id, pid]);
  const truth = useMemo(() => {
    if (!spots) return [];
    const t = spots[`true_${label}` as const] ?? [];
    return t.map((v, i) => (spots.usable?.[i] === false ? "not scored" : v === 1 ? "yes" : "no"));
  }, [spots, label]);
  const row = ev.per_patient.find((r) => r.variant === ev.maps_variant && r.patient === pid && r.label === label);

  return (
    <Card title="Look at one unseen patient: expert vs model" className="mt-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <select value={pid} onChange={(e) => setPid(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
          {patients.map((p) => <option key={p} value={p}>{p} · {ev.patients[p].subtype} · {ev.patients[p].spots} spots</option>)}
        </select>
        {LABELS.map((l) => (
          <button key={l} onClick={() => setLabel(l)} className={`rounded-full px-3 py-1 text-xs font-medium ${label === l ? "text-white" : "bg-slate-100 text-slate-600"}`}
                  style={label === l ? { background: LABEL_COLOUR[l] } : undefined}>{cap(l)}</button>
        ))}
        <span className="ml-auto text-sm text-slate-600">AUROC for this patient: <b>{fmt(row?.auroc)}</b></span>
      </div>
      {!spots ? <Loading /> : (
        <div className="grid gap-4 lg:grid-cols-2">
          <div>
            <div className="mb-1 text-xs font-semibold uppercase text-slate-500">Expert: {label} present?</div>
            <SpatialMap x={spots.x} y={spots.y} imageUrl={spots.has_image ? api.tumourspot.patientImage(ev.job_id, pid) : null}
                        imageSize={spots.image_size ?? null} spotDiameter={spots.spot_diameter_px} height={470}
                        categorical={truth} categoryOrder={["yes", "no", "not scored"]}
                        categoryColours={{ yes: LABEL_COLOUR[label], no: "#cbd5e1", "not scored": "#facc15" }}
                        hoverExtra={spots.expert_label} />
          </div>
          <div>
            <div className="mb-1 text-xs font-semibold uppercase text-slate-500">Model (never saw this patient): probability of {label}</div>
            <SpatialMap x={spots.x} y={spots.y} imageUrl={spots.has_image ? api.tumourspot.patientImage(ev.job_id, pid) : null}
                        imageSize={spots.image_size ?? null} spotDiameter={spots.spot_diameter_px} height={470}
                        numeric={spots[`p_${label}` as const]} numericLabel={`P(${label})`} colorscale={SCALE[label]}
                        hoverExtra={spots.expert_label} />
          </div>
        </div>
      )}
    </Card>
  );
}

function PredictPanel() {
  const samples = useApi(api.spatial.samples);
  const [key, setKey] = useState("");
  const [pred, setPred] = useState<TsPrediction | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const run = useJob((j) => { if (j.status === "completed") { setJobId(j.job_id); api.tumourspot.prediction(j.job_id).then(setPred); } });
  useEffect(() => {
    const ext = samples.data?.find((s) => !s.has_expert_labels);
    if (!key && ext) setKey(`${ext.dataset_id}|${ext.sample_id}`);
  }, [samples.data, key]);

  return (
    <Card title="Use the model on a new sample" className="mt-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs text-slate-500">Sample
          <select value={key} onChange={(e) => setKey(e.target.value)} className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm">
            {samples.data?.map((s) => <option key={`${s.dataset_id}|${s.sample_id}`} value={`${s.dataset_id}|${s.sample_id}`}>{s.label}{s.has_expert_labels ? " (training patient)" : " (new input)"}</option>)}
          </select>
        </label>
        <button onClick={() => { const [d, s] = key.split("|"); setPred(null); run.start(() => api.tumourspot.predict(d, s)); }} disabled={run.running || !key}
                className="inline-flex items-center gap-2 rounded-lg bg-ink-900 px-4 py-2 text-sm font-medium text-white hover:bg-ink-700 disabled:opacity-50">
          <Play size={15} /> {run.running ? "Predicting…" : "Predict"}
        </button>
        {run.job && run.running && <div className="w-60"><ProgressBar value={run.job.progress} /><div className="mt-1 text-xs text-slate-500">{run.job.message}</div></div>}
      </div>
      {run.error && <div className="mt-3"><ErrorBox message={run.error} /></div>}
      {run.job?.error_message && <div className="mt-3"><ErrorBox message={run.job.error_message} /></div>}
      {pred && jobId && (
        <div className="mt-4">
          <Note>{pred.warning} {pred.missing_gene_fraction > 0.05 && `${(pred.missing_gene_fraction * 100).toFixed(0)}% of the model's genes are missing in this sample and were treated as average.`}</Note>
          <div className="my-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            {LABELS.map((l) => <StatCard key={l} label={`Spots with ${l} (P ≥ 0.5)`} value={`${pred.pct_spots_predicted[l].toFixed(0)}%`} hint={`mean probability ${pred.mean_probability[l].toFixed(2)}`} />)}
            <StatCard label="Spots" value={pred.n_spots.toLocaleString()} hint={<a className="inline-flex items-center gap-1 text-brand-700 hover:underline" href={api.tumourspot.predictionCsv(jobId)}><Download size={11} /> per-spot CSV</a>} />
          </div>
          <div className="grid gap-4 xl:grid-cols-3">
            {LABELS.map((l) => (
              <div key={l}>
                <div className="mb-1 text-xs font-semibold uppercase" style={{ color: LABEL_COLOUR[l] }}>P({l})</div>
                <SpatialMap x={pred.spots.x} y={pred.spots.y} imageUrl={pred.spots.has_image ? api.tumourspot.predictionImage(jobId) : null}
                            imageSize={pred.spots.image_size ?? null} spotDiameter={pred.spots.spot_diameter_px} height={400}
                            numeric={pred.spots[`p_${l}` as const]} numericLabel={`P(${l})`} colorscale={SCALE[l]} />
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}
