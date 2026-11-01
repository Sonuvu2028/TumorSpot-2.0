export type JobStatus = "queued" | "running" | "completed" | "failed";

export interface Job {
  job_id: string;
  dataset_id: string | null;
  analysis_type: string;
  parameters: Record<string, unknown>;
  status: JobStatus;
  progress: number;
  message: string;
  error_message: string | null;
  result_id: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface Dataset {
  dataset_id: string;
  dataset_name: string;
  cancer_type: string;
  dataset_type: string;
  file_paths: Record<string, string>;
  metadata: Record<string, unknown> & {
    role?: string;
    source?: string;
    license?: string;
    citation?: string;
    computed?: Record<string, number | string>;
  };
  upload_date: string;
  validation_status: "available" | "partial" | "missing";
  builtin?: boolean;
  how_to_get?: string | null;
}

export interface Overview {
  app: string;
  tagline: string;
  disclaimer: string;
  datasets_total: number;
  datasets_available: number;
  spatial_spots_analysed: number;
  max_genes_in_a_dataset: number;
  jobs_total: number;
  jobs_completed: number;
  jobs_running: number;
  jobs_failed: number;
  trained_models: number;
  reports: number;
  recent_jobs: Job[];
}

export interface SettingsInfo {
  project_root: string;
  storage: string;
  compute: string;
  random_seed: number;
  max_upload_mb: number;
  software_versions: Record<string, string>;
  disclaimer: string;
}

export interface SpatialSampleInfo {
  dataset_id: string;
  sample_id: string;
  label: string;
  has_expert_labels: boolean;
  subtype: string | null;
}

export interface SpatialResultListItem {
  job_id: string;
  dataset_id: string;
  sample_id: string;
  created_at: string;
  metrics: { n_spots: number; n_genes: number; n_clusters: number; ari_vs_expert?: number };
  has_expert_labels: boolean;
}

export interface GeneRow { gene: string; logfc: number; padj: number }

export interface SpatialResult {
  job_id: string;
  created_at: string;
  dataset_id: string;
  sample_id: string;
  parameters: Record<string, number>;
  validation: Record<string, unknown> & { problems: string[]; image_size_px?: [number, number] };
  image_path: string | null;
  image_scale: number;
  spot_diameter_fullres: number;
  qc: { spots_before: number; spots_after: number; genes_before: number; genes_after: number; has_mito_genes: boolean;
        median_counts: number; median_genes: number; median_pct_mt: number };
  pca_variance_ratio: number[];
  n_pcs_used: number;
  n_hvg: number;
  clusters: { cluster: string; spots: number }[];
  cluster_markers: Record<string, GeneRow[]>;
  marker_method: string;
  nhood: { clusters: string[]; zscore: number[][]; p_approx: number[][]; interactions: number[][]; graph: string; null_model: string };
  abundance_top20: { rank: number; gene: string; total_counts: number; share_of_all_counts_pct: number; spots_detected_pct: number }[];
  abundance_rule: string;
  genes_of_interest: { gene: string; present: boolean; rank?: number; total_counts?: number; spots_detected_pct?: number; note?: string }[];
  label_agreement: { ari: number; nmi: number; spots_compared: number; note: string; crosstab: Record<string, Record<string, number>> } | null;
  timings: Record<string, number>;
  metrics: Record<string, number>;
}

export interface SpotData {
  x: number[]; y: number[]; cluster: string[]; umap1: number[]; umap2: number[];
  total_counts: number[]; n_genes: number[]; pct_mt: number[];
  spot_diameter_px: number; image_size: [number, number] | null; has_image: boolean;
  expert_label?: string[];
}

export interface QcData {
  total_counts: number[]; n_genes: number[]; pct_mt: number[]; qc_pass: boolean[];
  thresholds: { min_counts: number; min_genes: number; max_pct_mt: number };
}

export interface GeneExpression {
  gene: string;
  values: number[];
  cluster: string[];
  summary: { mean: number; pct_spots_detected: number; total_raw_counts: number };
  per_cluster: { cluster: string; mean: number; median: number; pct_detected: number; spots: number }[];
}

export type TsLabel = "tumour" | "stroma" | "immune";

export interface TsMetricRow {
  patient: string; subtype: string; variant: string; label: TsLabel; n_genes: number;
  auroc: number | null; avg_precision: number | null; f1: number; precision: number; recall: number;
  balanced_accuracy: number | null; n_positive: number; n_negative: number;
}

export interface TsEvaluation {
  job_id: string; created_at: string;
  chosen_variant: string; chosen_rule: string;
  summary: ({ variant: string; label: TsLabel } & Record<string, number | string | null>)[];
  per_patient: TsMetricRow[];
  confusion_pooled: Record<string, Record<TsLabel, number[][]>>;
  top_features: Record<TsLabel, { feature: string; weight: number }[]>;
  annotation_rules: Record<string, string>;
  markers: Record<TsLabel, string[]>;
  patients: Record<string, { subtype: string; spots: number; usable_spots: number; positives: Record<TsLabel, number> }>;
  n_common_genes: number; n_panel_genes_final: number; maps_variant: string; model: string; runtime_s: number;
  metrics: Record<string, number>;
}

export interface TsSpots {
  x: number[]; y: number[]; spot_diameter_px: number; has_image: boolean; image_size?: [number, number];
  expert_label?: string[]; usable?: boolean[];
  true_tumour?: number[]; true_stroma?: number[]; true_immune?: number[];
  p_tumour: number[]; p_stroma: number[]; p_immune: number[];
}

export interface TsPrediction {
  dataset_id: string; sample_id: string; n_spots: number;
  pct_spots_predicted: Record<TsLabel, number>; mean_probability: Record<TsLabel, number>;
  missing_gene_fraction: number; warning: string; variant: string;
  spots: TsSpots;
}

export interface ClsMetrics {
  accuracy: number; precision: number; recall: number; f1: number; roc_auc: number | null;
  confusion_matrix: number[][]; n: number;
}

export interface HistoEvaluation {
  job_id: string; created_at: string; task: string;
  test_image_level: ClsMetrics; test_patient_level: ClsMetrics; test_by_magnification: Record<string, ClsMetrics>;
  uncertainty: { band: [number, number]; share_flagged_uncertain: number; accuracy_on_confident: number | null; accuracy_all: number };
  history: { epoch: number; train_loss: number; val_loss: number; train_accuracy: number; val_accuracy: number; val_auroc: number }[];
  best_epoch: number; best_val_auroc: number;
  splits: Record<string, { patients: number; images: number; benign_patients: number; malignant_patients: number }>;
  overlap_check: Record<string, number>;
  architecture: string; image_preprocessing: string; runtime_s: number; limitations: string[];
}

export interface HistoPrediction {
  p_malignant: number; label: "benign" | "malignant" | "uncertain"; explained_class: string;
  image_size: [number, number]; tissue_fraction: number; original_png: string; heatmap_png: string;
  filename: string; note: string;
}

export interface TestImage { index: number; patient: string; magnification: string; subtype: string; true_label: string }

export interface ModelEntry {
  model_id: string; model_name: string; model_type: string; architecture: string; checkpoint_path: string;
  dataset_version: string; evaluation_metrics: Record<string, number>; model_version: string; task: string;
}

export interface ModuleStatus {
  module: string;
  implemented: boolean;
  planned_phase?: number;
  message?: string;
}
