import { Link } from "react-router-dom";
import Plot, { BASE_LAYOUT, PLOT_CONFIG, ramp } from "../components/Plot";
import { Card, Loading, Note, PageHeader, StatCard } from "../components/ui";
import { useApi } from "../hooks/useApi";
import { api } from "../services/api";
import type { ClsMetrics, HistoEvaluation, TsEvaluation } from "../types";

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "n/a" : `${(v * 100).toFixed(1)}%`);

export default function ModelPerformance() {
  const histo = useApi(api.histo.latest);
  const ts = useApi(api.tumourspot.latest);
  const models = useApi(api.models);
  return (
    <>
      <PageHeader title="Model Performance" subtitle="Every number here is measured on patients the model never saw. Results are kept separate per model and task." />
      <h2 className="mb-3 text-lg font-semibold text-ink-900">Histopathology · BreakHis benign vs malignant</h2>
      {histo.loading ? <Loading /> : histo.data ? <HistoSection ev={histo.data} /> :
        <Card><p className="text-sm text-slate-500">Not trained yet. Train it on the <Link className="text-brand-700 underline" to="/histopathology">Histopathology</Link> page.</p></Card>}

      <h2 className="mb-3 mt-8 text-lg font-semibold text-ink-900">TumourSpot · tumour / stroma / immune per spot</h2>
      {ts.loading ? <Loading /> : ts.data ? <TsSection ev={ts.data} /> :
        <Card><p className="text-sm text-slate-500">Not trained yet. Train it on the <Link className="text-brand-700 underline" to="/tumourspot">TumourSpot</Link> page.</p></Card>}

      <h2 className="mb-3 mt-8 text-lg font-semibold text-ink-900">Model registry</h2>
      <Card>
        {!models.data?.length ? <p className="text-sm text-slate-500">No models yet.</p> : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-slate-400"><tr><th className="pb-2">Model</th><th>Task</th><th>Data</th><th>Trained</th><th>Checkpoint</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {models.data.map((m) => (
                <tr key={m.model_id}><td className="py-2 font-medium">{m.model_name}</td><td>{m.task}</td><td className="text-xs text-slate-500">{m.dataset_version}</td>
                  <td className="text-xs text-slate-500">{new Date(m.model_version).toLocaleString()}</td><td className="font-mono text-[11px] text-slate-500">{m.checkpoint_path.split(/[\\/]/).pop()}</td></tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </>
  );
}

function Confusion({ m, labels }: { m: ClsMetrics; labels: [string, string] }) {
  const z = m.confusion_matrix;
  return (
    <Plot data={[{ type: "heatmap", z, x: labels.map((l) => `predicted ${l}`), y: labels.map((l) => `true ${l}`), colorscale: ramp("#1d4ed8", "#eff6ff"), showscale: false,
                   text: z.map((r) => r.map(String)) as unknown as string[], texttemplate: "%{text}", textfont: { size: 16 } }]}
          layout={{ ...BASE_LAYOUT, height: 260, margin: { l: 95, r: 10, t: 10, b: 40 }, yaxis: { autorange: "reversed" } }}
          config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
  );
}

function HistoSection({ ev }: { ev: HistoEvaluation }) {
  const m = ev.test_image_level;
  const mags = Object.entries(ev.test_by_magnification);
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <StatCard label="Accuracy" value={pct(m.accuracy)} hint={`${m.n} test images`} />
        <StatCard label="Precision" value={pct(m.precision)} />
        <StatCard label="Recall (sensitivity)" value={pct(m.recall)} />
        <StatCard label="F1" value={m.f1.toFixed(3)} />
        <StatCard label="ROC-AUC" value={m.roc_auc?.toFixed(3) ?? "n/a"} />
      </div>
      <Note>
        Split by patient: {Object.entries(ev.splits).map(([s, v]) => `${s} ${v.patients} patients / ${v.images} images`).join(" · ")}.
        Patients shared between splits: <b>{Object.values(ev.overlap_check).reduce((a, b) => a + b, 0)}</b> (must be 0).
        Best epoch {ev.best_epoch} chosen on validation patients (AUROC {ev.best_val_auroc.toFixed(3)}).
      </Note>
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Confusion matrix (test images)"><Confusion m={m} labels={["benign", "malignant"]} /></Card>
        <Card title="Training curves">
          <Plot data={[
                  { type: "scatter", mode: "lines", name: "train loss", x: ev.history.map((h) => h.epoch), y: ev.history.map((h) => h.train_loss), line: { color: "#2a3754" } },
                  { type: "scatter", mode: "lines", name: "validation loss", x: ev.history.map((h) => h.epoch), y: ev.history.map((h) => h.val_loss), line: { color: "#be185d" } },
                  { type: "scatter", mode: "lines", name: "validation AUROC", x: ev.history.map((h) => h.epoch), y: ev.history.map((h) => h.val_auroc), yaxis: "y2", line: { color: "#16a34a", dash: "dot" } },
                ]}
                layout={{ ...BASE_LAYOUT, height: 260, xaxis: { title: { text: "epoch" } }, yaxis: { title: { text: "loss" } },
                          yaxis2: { overlaying: "y", side: "right", range: [0.5, 1], title: { text: "AUROC" } }, legend: { orientation: "h", y: 1.18 },
                          shapes: [{ type: "line", x0: ev.best_epoch, x1: ev.best_epoch, yref: "paper", y0: 0, y1: 1, line: { dash: "dash", color: "#94a3b8" } }] }}
                config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />
        </Card>
        <Card title="By magnification · patient level · uncertainty">
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-slate-400"><tr><th>Subset</th><th className="text-right">Accuracy</th><th className="text-right">AUROC</th><th className="text-right">n</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {mags.map(([k, v]) => <tr key={k}><td className="py-1">{k}</td><td className="text-right">{pct(v.accuracy)}</td><td className="text-right">{v.roc_auc?.toFixed(3) ?? "n/a"}</td><td className="text-right">{v.n}</td></tr>)}
              <tr className="font-medium"><td className="py-1">Per patient (mean prob.)</td><td className="text-right">{pct(ev.test_patient_level.accuracy)}</td><td className="text-right">{ev.test_patient_level.roc_auc?.toFixed(3) ?? "n/a"}</td><td className="text-right">{ev.test_patient_level.n}</td></tr>
            </tbody>
          </table>
          <p className="mt-3 text-xs text-slate-600">"Uncertain" (P between {ev.uncertainty.band[0]} and {ev.uncertainty.band[1]}): <b>{pct(ev.uncertainty.share_flagged_uncertain)}</b> of test images. Accuracy on the rest: <b>{pct(ev.uncertainty.accuracy_on_confident)}</b> (vs {pct(ev.uncertainty.accuracy_all)} on all).</p>
        </Card>
      </div>
      <Card title="Method and limitations">
        <p className="text-sm text-slate-600">{ev.architecture}. {ev.image_preprocessing}.</p>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-600">{ev.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
      </Card>
    </div>
  );
}

function TsSection({ ev }: { ev: TsEvaluation }) {
  const rows = ev.summary.filter((s) => s.variant === ev.chosen_variant);
  return (
    <div className="grid gap-3 lg:grid-cols-4">
      {rows.map((r) => <StatCard key={r.label} label={`${r.label} · AUROC`} value={(r.auroc_mean as number).toFixed(3)} hint={`± ${(r.auroc_std as number).toFixed(3)} over 6 held-out patients`} />)}
      <StatCard label="Details" value={<Link className="text-base text-brand-700 hover:underline" to="/tumourspot">Open TumourSpot →</Link>} hint={`variant: ${ev.chosen_variant}`} />
    </div>
  );
}
