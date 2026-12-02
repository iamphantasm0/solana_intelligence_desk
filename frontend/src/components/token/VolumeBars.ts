import { HistogramSeries, LineSeries, type IChartApi, type ISeriesApi, type UTCTimestamp } from "lightweight-charts";

/** Rolling 24h volume as a line on its own bottom scale (not per-interval bars). */
export function addVolumeLine(
  chart: IChartApi,
  data: { time: number; value: number }[],
  color: string,
): ISeriesApi<"Line"> {
  const series = chart.addSeries(LineSeries, {
    priceScaleId: "volume",
    color,
    lineWidth: 1,
    priceFormat: { type: "volume" },
    lastValueVisible: false,
    priceLineVisible: false,
    crosshairMarkerVisible: false,
  });
  chart.priceScale("volume").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
  series.setData(data.map((d) => ({ time: d.time as UTCTimestamp, value: d.value })));
  return series;
}

/** Volume histogram on its own price scale, pinned to the bottom ~22% of the pane. */
export function addVolumeBars(
  chart: IChartApi,
  data: { time: number; value: number }[],
  color: string,
): ISeriesApi<"Histogram"> {
  const series = chart.addSeries(HistogramSeries, {
    priceScaleId: "volume",
    color,
    priceFormat: { type: "volume" },
    lastValueVisible: false,
    priceLineVisible: false,
  });
  chart.priceScale("volume").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
  series.setData(data.map((d) => ({ time: d.time as UTCTimestamp, value: d.value })));
  return series;
}
