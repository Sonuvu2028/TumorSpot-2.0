import { Download, FileText, Play } from "lucide-react";
import { Card, ErrorBox, Loading, Note, PageHeader, ProgressBar, StatusPill } from "../components/ui";
import { useApi } from "../hooks/useApi";
import { useJob } from "../hooks/useJob";
import { api, http } from "../services/api";

interface Report { report_id: string; report_path: string; generated_at: string; analysis_job_ids: string[] }

export default function Reports() {
  const reports = useApi(() => http.get<Report[]>("/api/reports").then((r) => r.data));
  const spatial = useApi(api.spatial.results);
  const gen = useJob(() => reports.refresh());

  return (
    <>
      <PageHeader title="Research Reports" subtitle="PDF reports built only from stored analysis results: datasets, methods and parameters, figures, model metrics, limitations and software versions." />
      <div className="grid gap-4 xl:grid-cols-[1fr_1.2fr]">
        <Card title="Generate a PDF report">
          <Note>The report covers the latest result of every module. Modules that have not been run are listed as "not run yet"; nothing is filled in.</Note>
          <button onClick={() => gen.start(() => http.post("/api/reports/generate").then((r) => r.data))} disabled={gen.running}
                  className="mt-4 inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
            <Play size={15} /> {gen.running ? "Generating…" : "Generate report"}
          </button>
          {gen.job && <div className="mt-3 space-y-1.5"><div className="flex justify-between text-xs"><span className="text-slate-500">{gen.job.message}</span><StatusPill status={gen.job.status} /></div><ProgressBar value={gen.job.progress} /></div>}
          {gen.job?.error_message && <div className="mt-3"><ErrorBox message={gen.job.error_message} /></div>}
          <h3 className="mb-2 mt-6 text-xs font-semibold uppercase text-slate-500">Generated reports</h3>
          {!reports.data ? <Loading /> : reports.data.length === 0 ? <p className="text-sm text-slate-500">None yet.</p> : (
            <ul className="divide-y divide-slate-100">
              {reports.data.map((r) => (
                <li key={r.report_id} className="flex items-center justify-between py-2 text-sm">
                  <span className="flex items-center gap-2"><FileText size={15} className="text-brand-600" /> {new Date(r.generated_at).toLocaleString()} <span className="text-xs text-slate-400">({r.analysis_job_ids.length} analyses)</span></span>
                  <a href={`/api/reports/${r.report_id}/download`} className="inline-flex items-center gap-1 text-brand-700 hover:underline"><Download size={13} /> PDF</a>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Data exports (CSV / AnnData)">
          {!spatial.data ? <Loading /> : spatial.data.length === 0 ? <p className="text-sm text-slate-500">Run a spatial analysis to get exports.</p> : (
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase text-slate-400"><tr><th className="pb-2">Spatial analysis</th><th>Exports</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {spatial.data.map((r) => (
                  <tr key={r.job_id}>
                    <td className="py-2"><div className="font-medium">{r.sample_id}</div><div className="text-xs text-slate-400">{new Date(r.created_at).toLocaleString()}</div></td>
                    <td className="space-x-3 text-xs">
                      {[["spots_csv", "clusters + coordinates"], ["markers_csv", "cluster genes"], ["abundance_csv", "abundant genes"], ["h5ad", ".h5ad"]].map(([k, l]) => (
                        <a key={k} href={api.spatial.exportUrl(r.job_id, k)} className="text-brand-700 hover:underline">{l}</a>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="mt-3 text-xs text-slate-500">TumourSpot per-spot predictions and Grad-CAM heatmaps can be downloaded on their own pages.</p>
        </Card>
      </div>
    </>
  );
}
