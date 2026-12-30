import { BarChart, CustomChart, LineChart, SankeyChart, ScatterChart, type BarSeriesOption, type CustomSeriesOption, type LineSeriesOption, type SankeySeriesOption, type ScatterSeriesOption } from "echarts/charts";
import { GridComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent, type GridComponentOption, type MarkAreaComponentOption, type MarkLineComponentOption, type TooltipComponentOption } from "echarts/components";
import * as echarts from "echarts/core";
import { LabelLayout } from "echarts/features";
import { CanvasRenderer, SVGRenderer } from "echarts/renderers";
import { paint } from "@/ui/colour";

/** Only the parts that a wrapper in this folder draws with. Nothing outside this folder imports ECharts. */
echarts.use([LineChart, BarChart, ScatterChart, SankeyChart, CustomChart, GridComponent, TooltipComponent, MarkLineComponent, MarkAreaComponent, LabelLayout, SVGRenderer, CanvasRenderer]);

export type ChartOption = echarts.ComposeOption<
  LineSeriesOption | BarSeriesOption | ScatterSeriesOption | SankeySeriesOption | CustomSeriesOption
  | GridComponentOption | TooltipComponentOption | MarkLineComponentOption | MarkAreaComponentOption
>;
export type SeriesOption = Extract<ChartOption["series"], unknown[]>[number];

export const FONT = '"IBM Plex Sans Condensed", "Arial Narrow", sans-serif';

let ready = false;
/** One look for every chart. Colours come from tokens.css, so the theme is made when the first chart appears. */
function theme(): string {
  if (!ready) {
    const ink3 = paint("--ink-3"), line1 = paint("--line-1"), line2 = paint("--line-2");
    const axis = {
      axisLine: { show: false, lineStyle: { color: line2 } }, axisTick: { show: false, lineStyle: { color: line2 }, length: 3 },
      axisLabel: { color: ink3, fontFamily: FONT, fontSize: 11, hideOverlap: true }, splitLine: { show: false, lineStyle: { color: line1 } }, splitArea: { show: false },
      nameTextStyle: { color: ink3, fontFamily: FONT, fontSize: 11 },
    };
    echarts.registerTheme("barrel", {
      backgroundColor: "transparent", textStyle: { fontFamily: FONT, fontSize: 11, color: paint("--ink-2") },
      categoryAxis: { ...axis, axisLine: { show: true, lineStyle: { color: line2 } } }, timeAxis: { ...axis, axisLine: { show: true, lineStyle: { color: line2 } } },
      valueAxis: { ...axis, splitLine: { show: true, lineStyle: { color: line1 } } },
      line: { symbol: "none", smooth: false, lineStyle: { width: 1.5 } }, bar: { itemStyle: { borderWidth: 0 } },
    });
    ready = true;
  }
  return "barrel";
}

export function createChart(element: HTMLElement, renderer: "svg" | "canvas", size: { width: number; height: number }) {
  return echarts.init(element, theme(), { renderer, ...size });
}
export type ChartInstance = ReturnType<typeof createChart>;
/** Charts with the same group share their crosshair. */
export const linkCharts = (group: string) => echarts.connect(group);
