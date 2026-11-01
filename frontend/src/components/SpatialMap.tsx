import { useMemo } from "react";
import type { Data, Layout } from "plotly.js";
import Plot, { CLUSTER_COLOURS, PLOT_CONFIG, type Scale } from "./Plot";

interface Props {
  x: number[];
  y: number[];
  imageUrl?: string | null;
  imageSize?: [number, number] | null;
  spotDiameter: number;
  categorical?: string[];
  categoryColours?: Record<string, string>;
  categoryOrder?: string[];
  numeric?: number[];
  numericLabel?: string;
  colorscale?: Scale;
  hoverExtra?: string[];
  height?: number;
  spotScale?: number;
  imageOpacity?: number;
}

/** Visium spots drawn over the H&E image (image pixel coordinates, y axis pointing down). */
export default function SpatialMap({
  x, y, imageUrl, imageSize, spotDiameter, categorical, categoryColours, categoryOrder, numeric, numericLabel,
  colorscale = "Viridis", hoverExtra, height = 620, spotScale = 1.15, imageOpacity = 1,
}: Props) {
  const { traces, layout } = useMemo(() => {
    const pad = spotDiameter * 3;
    const [w, h] = imageSize ?? [Math.max(...x) + pad, Math.max(...y) + pad];
    const x0 = Math.max(0, Math.min(...x) - pad), x1 = Math.min(w, Math.max(...x) + pad);
    const y0 = Math.max(0, Math.min(...y) - pad), y1 = Math.min(h, Math.max(...y) + pad);
    const size = Math.max(2, (spotDiameter * (height - 30)) / Math.max(x1 - x0, y1 - y0) * spotScale);
    const text = hoverExtra ?? x.map(() => "");

    let traces: Data[];
    if (categorical) {
      const cats = categoryOrder ?? Array.from(new Set(categorical)).sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
      traces = cats.map((cat, i) => {
        const idx = categorical.flatMap((c, j) => (c === cat ? [j] : []));
        return {
          type: "scattergl", mode: "markers", name: `${cat} (${idx.length})`,
          x: idx.map((j) => x[j]), y: idx.map((j) => y[j]), text: idx.map((j) => text[j]),
          marker: { size, color: categoryColours?.[cat] ?? CLUSTER_COLOURS[i % CLUSTER_COLOURS.length], opacity: 0.85 },
          hovertemplate: `<b>${cat}</b><br>%{text}<extra></extra>`,
        } as Data;
      });
    } else {
      traces = [{
        type: "scattergl", mode: "markers", x, y, text,
        marker: { size, color: numeric, colorscale, opacity: 0.9, colorbar: { title: { text: numericLabel ?? "" }, thickness: 12 } },
        hovertemplate: `${numericLabel ?? "value"}: %{marker.color:.2f}<br>%{text}<extra></extra>`,
      } as Data];
    }

    const layout: Partial<Layout> = {
      height,
      margin: { l: 0, r: 0, t: 0, b: 0 },
      paper_bgcolor: "white",
      plot_bgcolor: "white",
      xaxis: { range: [x0, x1], visible: false, constrain: "domain" },
      yaxis: { range: [y1, y0], visible: false, scaleanchor: "x", scaleratio: 1 },
      legend: { orientation: "h", y: -0.02, font: { size: 11 } },
      dragmode: "pan",
      images: imageUrl
        ? [{ source: imageUrl, xref: "x", yref: "y", x: 0, y: 0, sizex: w, sizey: h, sizing: "stretch", layer: "below", opacity: imageOpacity }]
        : [],
    };
    return { traces, layout };
  }, [x, y, imageUrl, imageSize, spotDiameter, categorical, categoryColours, categoryOrder, numeric, numericLabel, colorscale, hoverExtra, height, spotScale, imageOpacity]);

  return <Plot data={traces} layout={layout} config={PLOT_CONFIG} style={{ width: "100%" }} useResizeHandler />;
}
