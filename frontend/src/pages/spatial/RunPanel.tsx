import { useEffect, useState } from "react";
import { Play, Upload } from "lucide-react";
import { Card, ErrorBox, ProgressBar, StatusPill } from "../../components/ui";
import { useApi } from "../../hooks/useApi";
import { useJob } from "../../hooks/useJob";
import { api, errorText } from "../../services/api";
import type { Job } from "../../types";

const PARAM_INFO: Record<string, { label: string; step: number; help: string }> = {
  min_counts: { label: "Min counts / spot", step: 50, help: "Drop spots with fewer total counts" },
  min_genes: { label: "Min genes / spot", step: 50, help: "Drop spots with fewer detected genes" },
  max_pct_mt: { label: "Max mitochondrial %", step: 1, help: "Drop damaged spots (if MT genes exist)" },
  min_cells: { label: "Min spots / gene", step: 1, help: "Drop genes seen in fewer spots" },
  n_top_genes: { label: "Variable genes (Seurat v3)", step: 100, help: "Genes used for PCA" },
  scale_max: { label: "Scale clip value", step: 1, help: "Cap after scaling" },
  n_pcs: { label: "PCA components", step: 5, help: "PRD default 50" },
  n_neighbors: { label: "Neighbours", step: 1, help: "PRD default 10" },
  resolution: { label: "Leiden resolution", step: 0.1, help: "Higher = more clusters" },
  nhood_perms: { label: "Enrichment permutations", step: 100, help: "Random shuffles for the null model" },
};

export default function RunPanel({ onFinished }: { onFinished: (jobId: string) => void }) {
  const samples = useApi(api.spatial.samples);
  const defaults = useApi(api.spatial.defaults);
  const [sampleKey, setSampleKey] = useState("");
  const [params, setParams] = useState<Record<string, number>>({});
  const [showParams, setShowParams] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);
  const { job, error, running, start } = useJob((j: Job) => j.status === "completed" && onFinished(j.job_id));

  useEffect(() => {
    if (!sampleKey && samples.data?.length) setSampleKey(`${samples.data[0].dataset_id}|${samples.data[0].sample_id}`);
  }, [samples.data, sampleKey]);
  useEffect(() => {
    if (defaults.data) setParams(Object.fromEntries(Object.entries(defaults.data).filter(([k]) => k in PARAM_INFO)));
  }, [defaults.data]);

  const run = () => {
    const [ds, sid] = sampleKey.split("|");
    start(() => api.spatial.analyze(ds, sid, params));
  };

  const onUpload = async (file: File | undefined) => {
    if (!file) return;
    setUploadMsg(`Uploading and validating ${file.name}…`);
    try {
      const ds = await api.spatial.upload(file);
      setUploadMsg(ds.validation_status === "available" ? `Added "${ds.dataset_name}". Select it above and run.` : `Uploaded, but validation failed.`);
      await samples.refresh();
      setSampleKey(`${ds.dataset_id}|${ds.dataset_id}`);
    } catch (e) {
      setUploadMsg(errorText(e));
    }
  };

  return (
    <Card title="Run a spatial analysis">
      <label className="text-xs font-medium text-slate-500">Tissue sample</label>
      <select value={sampleKey} onChange={(e) => setSampleKey(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
        {samples.data?.map((s) => (
          <option key={`${s.dataset_id}|${s.sample_id}`} value={`${s.dataset_id}|${s.sample_id}`}>
            {s.label}{s.has_expert_labels ? " · expert labels" : ""}
          </option>
        ))}
      </select>

      <button onClick={() => setShowParams(!showParams)} className="mt-3 text-xs font-medium text-brand-700 hover:underline">
        {showParams ? "Hide" : "Show"} analysis parameters
      </button>
      {showParams && (
        <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-2">
          {Object.entries(PARAM_INFO).map(([k, info]) => (
            <label key={k} className="text-xs text-slate-500" title={info.help}>
              {info.label}
              <input type="number" step={info.step} value={params[k] ?? ""}
                     onChange={(e) => setParams({ ...params, [k]: Number(e.target.value) })}
                     className="mt-0.5 w-full rounded-md border border-slate-300 px-2 py-1 text-sm text-slate-800" />
            </label>
          ))}
        </div>
      )}

      <button onClick={run} disabled={running || !sampleKey}
              className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50">
        <Play size={16} /> {running ? "Running…" : "Run analysis"}
      </button>

      {error && <div className="mt-3"><ErrorBox message={error} /></div>}
      {job && (
        <div className="mt-4 space-y-1.5">
          <div className="flex items-center justify-between text-xs"><span className="text-slate-500">{job.message}</span><StatusPill status={job.status} /></div>
          <ProgressBar value={job.progress} />
          {job.error_message && <ErrorBox message={job.error_message} />}
        </div>
      )}

      <div className="mt-5 border-t border-slate-100 pt-4">
        <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-600 hover:text-brand-700">
          <Upload size={14} /> Upload a new Visium sample (.zip of Space Ranger output, or .h5ad)
          <input type="file" accept=".zip,.h5ad" className="hidden" onChange={(e) => onUpload(e.target.files?.[0])} />
        </label>
        {uploadMsg && <p className="mt-2 text-xs text-slate-500">{uploadMsg}</p>}
      </div>
    </Card>
  );
}
