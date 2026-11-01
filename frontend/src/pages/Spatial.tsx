import { useSearchParams } from "react-router-dom";
import { Card, Loading, PageHeader } from "../components/ui";
import { useApi } from "../hooks/useApi";
import { api } from "../services/api";
import ResultView from "./spatial/ResultView";
import RunPanel from "./spatial/RunPanel";

export default function Spatial() {
  const [params, setParams] = useSearchParams();
  const results = useApi(api.spatial.results);
  const jobId = params.get("job") ?? results.data?.[0]?.job_id ?? null;

  const select = (id: string) => setParams({ job: id });

  return (
    <>
      <PageHeader title="Spatial Transcriptomics"
                  subtitle="Breast cancer Visium data: quality control → normalisation → Seurat v3 genes → PCA → UMAP → Leiden clusters → tissue maps → Squidpy neighbourhood enrichment." />
      <div className="grid gap-6 xl:grid-cols-[340px_1fr]">
        <div className="space-y-4">
          <RunPanel onFinished={async (id) => { await results.refresh(); select(id); }} />
          <Card title="Finished analyses">
            {!results.data ? <Loading /> : results.data.length === 0 ? (
              <p className="text-sm text-slate-500">None yet. Run one above.</p>
            ) : (
              <ul className="max-h-80 space-y-1 overflow-y-auto">
                {results.data.map((r) => (
                  <li key={r.job_id}>
                    <button onClick={() => select(r.job_id)}
                            className={`w-full rounded-lg px-3 py-2 text-left text-sm ${r.job_id === jobId ? "bg-brand-50 text-brand-700" : "hover:bg-slate-50"}`}>
                      <div className="font-medium">{r.sample_id}</div>
                      <div className="text-xs text-slate-500">{r.metrics.n_spots} spots · {r.metrics.n_clusters} clusters · {new Date(r.created_at).toLocaleTimeString()}</div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
        <div className="min-w-0">
          {jobId ? <ResultView key={jobId} jobId={jobId} /> : (
            <Card><p className="text-sm text-slate-500">Choose a sample and press <b>Run analysis</b>. Results appear here.</p></Card>
          )}
        </div>
      </div>
    </>
  );
}
