import { useState } from "react";
import { Card, ErrorBox, Loading, PageHeader, ProgressBar, StatusPill } from "../components/ui";
import { useApi } from "../hooks/useApi";
import { api, errorText } from "../services/api";
import type { Job } from "../types";

export default function Settings() {
  const { data, error, loading } = useApi(api.settings);
  const [job, setJob] = useState<Job | null>(null);
  const [jobError, setJobError] = useState<string | null>(null);

  async function runSelftest() {
    setJobError(null);
    try {
      let j = await api.selftest();
      setJob(j);
      while (j.status === "queued" || j.status === "running") {
        await new Promise((r) => setTimeout(r, 500));
        j = await api.job(j.job_id);
        setJob(j);
      }
    } catch (e) {
      setJobError(errorText(e));
    }
  }

  return (
    <>
      <PageHeader title="Settings" subtitle="Environment, storage and software versions recorded with every analysis for reproducibility." />
      {error && <ErrorBox message={error} />}
      {loading && !data && <Loading />}
      {data && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Environment">
            <dl className="grid grid-cols-[140px_1fr] gap-y-2 text-sm">
              <dt className="text-slate-400">Project folder</dt><dd className="font-mono text-xs text-slate-600">{data.project_root}</dd>
              <dt className="text-slate-400">Storage</dt><dd className="text-slate-600">{data.storage}</dd>
              <dt className="text-slate-400">Compute</dt><dd className="text-slate-600">{data.compute}</dd>
              <dt className="text-slate-400">Random seed</dt><dd className="text-slate-600">{data.random_seed}</dd>
              <dt className="text-slate-400">Max upload</dt><dd className="text-slate-600">{data.max_upload_mb} MB</dd>
            </dl>
          </Card>
          <Card title="Software versions">
            <table className="w-full text-sm">
              <tbody className="divide-y divide-slate-100">
                {Object.entries(data.software_versions).map(([k, v]) => (
                  <tr key={k}><td className="py-1.5 text-slate-500">{k}</td><td className="py-1.5 text-right font-mono text-xs text-slate-700">{v}</td></tr>
                ))}
              </tbody>
            </table>
          </Card>
          <Card title="Background job system check">
            <p className="text-sm text-slate-500">Runs a 3-second test job to confirm long analyses can run in the background with live progress. It does not run any analysis.</p>
            <button onClick={runSelftest} className="mt-3 rounded-lg bg-ink-900 px-4 py-2 text-sm font-medium text-white hover:bg-ink-700">Run self-test</button>
            {jobError && <div className="mt-3"><ErrorBox message={jobError} /></div>}
            {job && (
              <div className="mt-4 space-y-2">
                <div className="flex items-center justify-between text-sm"><span className="font-mono text-xs">{job.job_id}</span><StatusPill status={job.status} /></div>
                <ProgressBar value={job.progress} />
                <div className="text-xs text-slate-500">{job.message}</div>
              </div>
            )}
          </Card>
        </div>
      )}
    </>
  );
}
