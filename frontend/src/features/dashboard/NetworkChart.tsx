import { LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

echarts.use([LineChart, GridComponent, TooltipComponent, CanvasRenderer]);

interface ChartPoint {
  label: string;
  upload: number;
  download: number;
}

interface NetworkChartProps {
  uploadBps: number;
  downloadBps: number;
  sampledAt: string | null;
}

function formatAxisRate(value: number): string {
  if (value >= 1024 * 1024) return `${(value / 1024 / 1024).toFixed(1)} MB/s`;
  if (value >= 1024) return `${(value / 1024).toFixed(0)} KB/s`;
  return `${Math.round(value)} B/s`;
}

export function NetworkChart({ uploadBps, downloadBps, sampledAt }: NetworkChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<ReturnType<typeof echarts.init> | null>(null);
  const [points, setPoints] = useState<ChartPoint[]>([]);

  useEffect(() => {
    if (!sampledAt) return;
    const label = new Date(sampledAt).toLocaleTimeString("zh-CN", {
      hour12: false,
      minute: "2-digit",
      second: "2-digit",
    });
    setPoints((current) => {
      if (current.length && current[current.length - 1].label === label) {
        return current;
      }
      return [
        ...current.slice(-59),
        { label, upload: uploadBps, download: downloadBps },
      ];
    });
  }, [sampledAt, uploadBps, downloadBps]);

  useEffect(() => {
    if (!containerRef.current) return;
    const chart = echarts.init(containerRef.current, undefined, {
      renderer: "canvas",
    });
    chartRef.current = chart;
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(containerRef.current);
    return () => {
      observer.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;
    chart.setOption(
      {
        animationDuration: 220,
        grid: { left: 4, right: 4, top: 6, bottom: 2 },
        tooltip: {
          trigger: "axis",
          backgroundColor: "rgba(8, 13, 23, 0.96)",
          borderColor: "rgba(255,255,255,0.1)",
          textStyle: { color: "#cbd5e1", fontSize: 11 },
          formatter: (params: unknown) => {
            const list = params as Array<{ axisValue: string; seriesName: string; value: number }>;
            if (!list.length) return "";
            const rows = list
              .map(
                (item) =>
                  `<div style="display:flex;gap:12px;justify-content:space-between"><span>${item.seriesName}</span><span style="font-family:monospace">${formatAxisRate(item.value)}</span></div>`,
              )
              .join("");
            return `<div style="font-size:10px;color:#64748b;margin-bottom:4px">${list[0].axisValue}</div>${rows}`;
          },
        },
        xAxis: {
          type: "category",
          data: points.map((point) => point.label),
          show: false,
          boundaryGap: false,
        },
        yAxis: {
          type: "value",
          show: false,
          min: 0,
        },
        series: [
          {
            name: "下载",
            type: "line",
            data: points.map((point) => point.download),
            showSymbol: false,
            smooth: 0.35,
            lineStyle: { width: 1.6, color: "#22d3ee" },
            areaStyle: {
              color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                { offset: 0, color: "rgba(34,211,238,0.22)" },
                { offset: 1, color: "rgba(34,211,238,0)" },
              ]),
            },
          },
          {
            name: "上传",
            type: "line",
            data: points.map((point) => point.upload),
            showSymbol: false,
            smooth: 0.35,
            lineStyle: { width: 1.6, color: "#8b5cf6" },
            areaStyle: {
              color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                { offset: 0, color: "rgba(139,92,246,0.18)" },
                { offset: 1, color: "rgba(139,92,246,0)" },
              ]),
            },
          },
        ],
      },
      { notMerge: true },
    );
  }, [points]);

  return (
    <div className="relative">
      <div ref={containerRef} className="h-[150px] w-full" />
      {points.length === 0 ? (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-[11px] text-slate-600">
          等待网络采样…
        </div>
      ) : null}
    </div>
  );
}
