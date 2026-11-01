import axios from "axios";
import type {
  Dataset, GeneExpression, HistoEvaluation, HistoPrediction, Job, ModelEntry, ModuleStatus, TestImage, Overview, QcData, SettingsInfo, SpatialResult, SpatialResultListItem,
  SpatialSampleInfo, SpotData, TsEvaluation, TsPrediction, TsSpots,
} from "../types";

export const http = axios.create({ baseURL: "/", timeout: 60_000 });

export function errorText(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (!err.response) return "Cannot reach the TumorSpot backend. Is it running on port 8000?";
    return `${err.response.status}: ${err.message}`;
  }
  return String(err);
}

export const api = {
  overview: () => http.get<Overview>("/api/overview").then((r) => r.data),
  settings: () => http.get<SettingsInfo>("/api/settings").then((r) => r.data),
  datasets: () => http.get<Dataset[]>("/api/datasets").then((r) => r.data),
  jobs: () => http.get<Job[]>("/api/jobs").then((r) => r.data),
  job: (id: string) => http.get<Job>(`/api/jobs/${id}`).then((r) => r.data),
  selftest: () => http.post<Job>("/api/jobs/selftest").then((r) => r.data),
  moduleStatus: (key: string) => http.get<ModuleStatus>(`/api/${key}/status`).then((r) => r.data),

  spatial: {
    samples: () => http.get<SpatialSampleInfo[]>("/api/spatial/samples").then((r) => r.data),
    defaults: () => http.get<Record<string, number>>("/api/spatial/defaults").then((r) => r.data),
    analyze: (dataset_id: string, sample_id: string, params: Record<string, number>) =>
      http.post<Job>("/api/spatial/analyze", { dataset_id, sample_id, params }).then((r) => r.data),
    results: () => http.get<SpatialResultListItem[]>("/api/spatial/results").then((r) => r.data),
    result: (job: string) => http.get<SpatialResult>(`/api/spatial/results/${job}`).then((r) => r.data),
    spots: (job: string) => http.get<SpotData>(`/api/spatial/results/${job}/spots`).then((r) => r.data),
    qc: (job: string) => http.get<QcData>(`/api/spatial/results/${job}/qc`).then((r) => r.data),
    genes: (job: string, q: string) => http.get<string[]>(`/api/spatial/results/${job}/genes`, { params: { q } }).then((r) => r.data),
    gene: (job: string, gene: string) => http.get<GeneExpression>(`/api/spatial/results/${job}/gene/${encodeURIComponent(gene)}`).then((r) => r.data),
    upload: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return http.post<Dataset>("/api/spatial/upload", form, { timeout: 600_000 }).then((r) => r.data);
    },
    imageUrl: (job: string) => `/api/spatial/results/${job}/image`,
    exportUrl: (job: string, kind: string) => `/api/spatial/results/${job}/export/${kind}`,
    geneCsvUrl: (job: string, gene: string) => `/api/spatial/results/${job}/gene/${encodeURIComponent(gene)}/csv`,
  },

  models: () => http.get<ModelEntry[]>("/api/models").then((r) => r.data),

  histo: {
    train: () => http.post<Job>("/api/histopathology/train").then((r) => r.data),
    latest: () => http.get<HistoEvaluation>("/api/histopathology/evaluations/latest").then((r) => r.data),
    testImages: () => http.get<TestImage[]>("/api/histopathology/test-images", { params: { n: 12 } }).then((r) => r.data),
    testImageUrl: (i: number) => `/api/histopathology/test-images/${i}`,
    analyze: (file: Blob, name: string) => {
      const form = new FormData();
      form.append("file", file, name);
      return http.post<Job>("/api/histopathology/analyze", form).then((r) => r.data);
    },
    result: (job: string) => http.get<HistoPrediction>(`/api/histopathology/results/${job}`).then((r) => r.data),
    heatmapUrl: (job: string) => `/api/histopathology/heatmap/${job}`,
  },

  tumourspot: {
    train: () => http.post<Job>("/api/tumourspot/train").then((r) => r.data),
    latest: () => http.get<TsEvaluation>("/api/tumourspot/evaluations/latest").then((r) => r.data),
    patient: (job: string, pid: string) => http.get<TsSpots>(`/api/tumourspot/evaluations/${job}/patients/${pid}`).then((r) => r.data),
    patientImage: (job: string, pid: string) => `/api/tumourspot/evaluations/${job}/patients/${pid}/image`,
    predict: (dataset_id: string, sample_id: string) => http.post<Job>("/api/tumourspot/predict", { dataset_id, sample_id }).then((r) => r.data),
    prediction: (job: string) => http.get<TsPrediction>(`/api/tumourspot/predictions/${job}`).then((r) => r.data),
    predictionImage: (job: string) => `/api/tumourspot/predictions/${job}/image`,
    predictionCsv: (job: string) => `/api/tumourspot/predictions/${job}/csv`,
  },
};
