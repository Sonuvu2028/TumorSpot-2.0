import { useState } from "react";
import { Link } from "react-router-dom";
import { Download, Play, Upload } from "lucide-react";
import { Card, ErrorBox, Loading, Note, PageHeader, ProgressBar, StatCard, StatusPill } from "../components/ui";
import { useApi } from "../hooks/useApi";
import { useJob } from "../hooks/useJob";
import { api } from "../services/api";
import type { HistoPrediction, TestImage } from "../types";

const LABEL_STYLE: Record<string, string> = {
  malignant: "bg-rose-600 text-white", benign: "bg-emerald-600 text-white", uncertain: "bg-amber-500 text-white",
};

export default function Histopathology() {
  const evaluation = useApi(api.histo.latest);
  const train = useJob(() => evaluation.refresh());
  const noModel = evaluation.error?.includes("No histopathology model");

  return (
    <>
      <PageHeader title="Histopathology"
                  subtitle="Breast tissue microscope image → benign or malignant, with a Grad-CAM heatmap showing where the model looked. Trained on BreakHis (82 patients), tested on patients it never saw." />
      {evaluation.loading && <Loading />}
      {(noModel || train.job) && !evaluation.data && (
        <Card className="mb-4">
          <p className="text-sm text-slate-600">No model yet. Training extracts ResNet18 features from all 7,909 images on the CPU (about 15–25 minutes), then trains the classifier.</p>
          <button onClick={() => train.start(api.histo.train)} disabled={train.running}
                  className="mt-3 inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
            <Play size={15} /> {train.running ? "Training…" : "Train model"}
          </button>
          {train.job && (
            <div className="mt-3 max-w-xl space-y-1.5">
              <div className="flex justify-between text-xs"><span className="text-slate-500">{train.job.message}</span><StatusPill status={train.job.status} /></div>
              <ProgressBar value={train.job.progress} />
              {train.job.error_message && <ErrorBox message={train.job.error_message} />}
            </div>
          )}
        </Card>
      )}
      {evaluation.data && (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-5">
            <StatCard label="Test accuracy" value={`${(evaluation.data.test_image_level.accuracy * 100).toFixed(1)}%`} hint="images from unseen patients" />
            <StatCard label="ROC-AUC" value={evaluation.data.test_image_level.roc_auc?.toFixed(3) ?? "n/a"} />
            <StatCard label="F1 (malignant)" value={evaluation.data.test_image_level.f1.toFixed(3)} />
            <StatCard label="Patient-level accuracy" value={`${(evaluation.data.test_patient_level.accuracy * 100).toFixed(0)}%`} hint={`${evaluation.data.test_patient_level.n} test patients`} />
            <StatCard label="More details" value={<Link className="text-base text-brand-700 hover:underline" to="/models">Model performance →</Link>} />
          </div>
          <Analyzer />
        </>
      )}
    </>
  );
}

function Analyzer() {
  const tests = useApi(api.histo.testImages);
  const [result, setResult] = useState<HistoPrediction | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [truth, setTruth] = useState<TestImage | null>(null);
  const [opacity, setOpacity] = useState(0.45);
  const run = useJob((j) => { if (j.status === "completed") { setJobId(j.job_id); api.histo.result(j.job_id).then(setResult); } });

  const analyzeBlob = (blob: Blob, name: string, t: TestImage | null) => {
    setResult(null); setTruth(t);
    run.start(() => api.histo.analyze(blob, name));
  };
  const pickTest = async (t: TestImage) => {
    const blob = await fetch(api.histo.testImageUrl(t.index)).then((r) => r.blob());
    analyzeBlob(blob, `test_${t.index}.png`, t);
  };

  return (
    <div className="grid gap-4 xl:grid-cols-[360px_1fr]">
      <div className="space-y-4">
        <Card title="Analyse an image">
          <label className="flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500 hover:border-brand-500">
            <Upload size={22} />
            <span><b className="text-ink-900">Upload</b> a PNG, JPG or TIFF breast tissue image</span>
            <input type="file" accept=".png,.jpg,.jpeg,.tif,.tiff" className="hidden"
                   onChange={(e) => { const f = e.target.files?.[0]; if (f) analyzeBlob(f, f.name, null); }} />
          </label>
          {run.running && run.job && <div className="mt-3"><ProgressBar value={run.job.progress} /><div className="mt-1 text-xs text-slate-500">{run.job.message}</div></div>}
          {run.error && <div className="mt-3"><ErrorBox message={run.error} /></div>}
          {run.job?.error_message && <div className="mt-3"><ErrorBox message={run.job.error_message} /></div>}
        </Card>
        <Card title="…or pick an image from an unseen test patient">
          {!tests.data ? <Loading /> : (
            <div className="grid grid-cols-3 gap-2">
              {tests.data.map((t) => (
                <button key={t.index} onClick={() => pickTest(t)} title={`${t.subtype} · ${t.magnification}`}
                        className="group overflow-hidden rounded-lg border border-slate-200 hover:border-brand-500">
                  <img src={api.histo.testImageUrl(t.index)} alt={t.subtype} className="h-16 w-full object-cover" loading="lazy" />
                  <div className="px-1 py-0.5 text-[10px] text-slate-500">{t.magnification} · {t.true_label}</div>
                </button>
              ))}
            </div>
          )}
          <p className="mt-2 text-xs text-slate-500">These patients were held out from training and validation. Their true diagnosis is shown so you can check the model.</p>
        </Card>
      </div>

      <Card title="Result">
        {!result ? <p className="text-sm text-slate-500">Upload or pick an image to see the prediction and Grad-CAM heatmap.</p> : (
          <>
            <div className="mb-4 flex flex-wrap items-center gap-3">
              <span className={`rounded-full px-4 py-1.5 text-sm font-semibold ${LABEL_STYLE[result.label]}`}>{result.label.toUpperCase()}</span>
              <div className="min-w-56 flex-1">
                <div className="flex justify-between text-xs text-slate-500"><span>benign</span><span>P(malignant) = <b className="text-ink-900">{result.p_malignant.toFixed(3)}</b></span><span>malignant</span></div>
                <div className="relative mt-1 h-2.5 rounded-full bg-gradient-to-r from-emerald-400 via-amber-300 to-rose-500">
                  <div className="absolute -top-1 h-4.5 w-1 rounded bg-ink-900" style={{ left: `calc(${result.p_malignant * 100}% - 2px)` }} />
                </div>
              </div>
              {truth && <span className="text-sm text-slate-600">True diagnosis: <b>{truth.true_label}</b> ({truth.subtype})</span>}
            </div>
            {result.label === "uncertain" && <div className="mb-3"><Note>The model is unsure (probability between 0.35 and 0.65). A pathologist should decide.</Note></div>}
            {result.tissue_fraction < 0.3 && <div className="mb-3"><ErrorBox message={`Only ${(result.tissue_fraction * 100).toFixed(0)}% of this image looks like tissue; the result may be unreliable.`} /></div>}
            <div className="grid gap-4 lg:grid-cols-2">
              <div>
                <div className="mb-1 text-xs font-semibold uppercase text-slate-500">Original</div>
                <img src={`data:image/png;base64,${result.original_png}`} className="w-full rounded-lg border border-slate-200" alt="original" />
              </div>
              <div>
                <div className="mb-1 flex items-center justify-between text-xs font-semibold uppercase text-slate-500">
                  <span>Grad-CAM overlay ({result.explained_class})</span>
                  <input type="range" min={0} max={1} step={0.05} value={opacity} onChange={(e) => setOpacity(Number(e.target.value))} title="heatmap opacity" />
                </div>
                <div className="relative">
                  <img src={`data:image/png;base64,${result.original_png}`} className="w-full rounded-lg border border-slate-200" alt="overlay base" />
                  <img src={`data:image/png;base64,${result.heatmap_png}`} className="absolute inset-0 h-full w-full rounded-lg" style={{ opacity }} alt="grad-cam" />
                </div>
              </div>
            </div>
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-slate-500">{result.note} Red = more influence on the decision.</p>
              {jobId && <a href={api.histo.heatmapUrl(jobId)} className="inline-flex items-center gap-1 text-xs text-brand-700 hover:underline"><Download size={12} /> heatmap PNG</a>}
            </div>
          </>
        )}
      </Card>
    </div>
  );
}
