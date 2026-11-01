import createPlotlyComponent from "react-plotly.js/factory";
import Plotly from "plotly.js-dist-min";

/** Plotly chart component built on the small "dist-min" bundle. */
const Plot = createPlotlyComponent(Plotly);
export default Plot;

export const CLUSTER_COLOURS = [
  "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf",
  "#393b79", "#e7969c", "#637939", "#ad494a", "#a55194", "#6b6ecf", "#bd9e39", "#3182bd", "#31a354", "#843c39",
];

/** Explicit low→high colour ranges (some Plotly named scales run high→low or do not exist in plotly.js). */
export type Scale = string | [number, string][];
export const ramp = (to: string, from = "#f1f5f9"): [number, string][] => [[0, from], [1, to]];

export const PLOT_CONFIG = { displaylogo: false, responsive: true, scrollZoom: true } as const;

export const BASE_LAYOUT = {
  margin: { l: 50, r: 20, t: 10, b: 45 },
  paper_bgcolor: "white",
  plot_bgcolor: "white",
  font: { family: "Segoe UI, sans-serif", size: 12, color: "#334155" },
} as const;
