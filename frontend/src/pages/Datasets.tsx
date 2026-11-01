import { ExternalLink } from "lucide-react";
import { Card, ErrorBox, Loading, PageHeader, StatusPill } from "../components/ui";
import { useApi } from "../hooks/useApi";
import { api } from "../services/api";

const TYPE_LABEL: Record<string, string> = {
  spatial_visium_annotated: "Spatial (Visium) · expert-labelled",
  spatial_visium: "Spatial (Visium)",
  histopathology: "Histopathology images",
  multimodal_image: "Matched H&E image",
};

export default function Datasets() {
  const { data, error, loading } = useApi(api.datasets, 5000);

  return (
    <>
      <PageHeader title="Datasets" subtitle="Public breast cancer datasets used by TumorSpot, with source, licence and citation." />
      {error && <ErrorBox message={error} />}
      {loading && !data && <Loading />}
      <div className="grid gap-4 lg:grid-cols-2">
        {data?.map((d) => (
          <Card key={d.dataset_id}>
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-xs font-medium uppercase tracking-wide text-brand-600">{TYPE_LABEL[d.dataset_type] ?? d.dataset_type}</div>
                <h3 className="mt-1 font-semibold text-ink-900">{d.dataset_name}</h3>
              </div>
              <StatusPill status={d.validation_status} />
            </div>
            {d.metadata.role && <p className="mt-2 text-sm text-slate-600">{d.metadata.role}</p>}
            <dl className="mt-3 grid grid-cols-[110px_1fr] gap-x-3 gap-y-1 text-xs">
              <dt className="text-slate-400">ID</dt><dd className="font-mono text-slate-600">{d.dataset_id}</dd>
              {d.metadata.license && (<><dt className="text-slate-400">Licence</dt><dd className="text-slate-600">{d.metadata.license}</dd></>)}
              {d.metadata.source && (
                <><dt className="text-slate-400">Source</dt>
                  <dd className="text-slate-600">
                    {d.metadata.source.startsWith("http")
                      ? <a className="inline-flex items-center gap-1 text-brand-700 hover:underline" href={d.metadata.source} target="_blank" rel="noreferrer">website <ExternalLink size={11} /></a>
                      : d.metadata.source}
                  </dd></>
              )}
              {d.metadata.citation && (<><dt className="text-slate-400">Cite</dt><dd className="text-slate-600">{d.metadata.citation}</dd></>)}
            </dl>
            {d.how_to_get && <p className="mt-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">Not complete on disk yet. {d.how_to_get}</p>}
          </Card>
        ))}
      </div>
    </>
  );
}
