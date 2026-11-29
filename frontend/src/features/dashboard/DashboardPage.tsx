import {
  Activity,
  ArrowDownRight,
  ArrowUpRight,
  Clock3,
  Cpu,
  MemoryStick,
  Network,
  Radar,
  RefreshCw,
  Server,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import type { EventView, ServiceListItem, ServiceMetrics } from "@/api/types";
import { PageHeader } from "@/components/layout/Layout";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { StatusBadge } from "@/components/ui/status-badge";
import { useDevHub, useRealtimeEvent } from "@/context/DevHubContext";
import {
  formatBytes,
  formatBps,
  formatPercent,
  formatTime,
  relativeTime,
} from "@/lib/utils";
import { NetworkChart } from "./NetworkChart";

export function DashboardPage() {
  const {
    services,
    servicesLoading,
    servicesError,
    system,
    lastScanAt,
    metricFor,
    refreshAll,
    connected,
  } = useDevHub();
  const [events, setEvents] = useState<EventView[]>([]);
  const [eventsError, setEventsError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const loadEvents = useCallback(async () => {
    try {
      const response = await api.getEvents(20);
      setEvents(response.events);
      setEventsError(null);
    } catch (error) {
      setEventsError(error instanceof Error ? error.message : "加载最近事件失败");
    }
  }, []);

  useEffect(() => {
    void loadEvents();
    const timer = window.setInterval(() => void loadEvents(), 15000);
    return () => window.clearInterval(timer);
  }, [loadEvents]);

  useRealtimeEvent(
    ["service.status_changed", "service.updated", "service.event_created"],
    () => {
      void loadEvents();
    },
  );

  const items = services ?? [];
  const running = items.filter((service) => service.runtime.status === "RUNNING");

  const activePorts = useMemo(() => {
    const ports = new Set<string>();
    for (const service of running) {
      for (const port of service.ports) {
        ports.add(`${port.protocol}:${port.local_address}:${port.port}`);
      }
    }
    return ports.size;
  }, [running]);

  const totals = useMemo(() => {
    let cpu = 0;
    let memory = 0;
    for (const service of running) {
      const metrics = metricFor(service);
      cpu += metrics?.cpu_percent ?? 0;
      memory += metrics?.memory_rss_bytes ?? 0;
    }
    return { cpu, memory };
  }, [running, metricFor]);

  const ranked = useMemo(() => {
    const entries = running
      .map((service) => ({
        service,
        metrics: metricFor(service),
      }))
      .filter((entry) => entry.metrics !== null);
    const byCpu = [...entries]
      .sort((a, b) => (b.metrics?.cpu_percent ?? 0) - (a.metrics?.cpu_percent ?? 0))
      .slice(0, 5);
    const byMemory = [...entries]
      .sort(
        (a, b) =>
          (b.metrics?.memory_rss_bytes ?? 0) - (a.metrics?.memory_rss_bytes ?? 0),
      )
      .slice(0, 5);
    return { byCpu, byMemory };
  }, [running, metricFor]);

  async function handleRefresh() {
    setRefreshing(true);
    await Promise.all([refreshAll(), loadEvents()]);
    setRefreshing(false);
  }

  return (
    <div>
      <PageHeader
        title="Dashboard"
        description="本机开发服务的实时概览。所有指标来自后端对真实进程的采样。"
        actions={
          <>
            <span className="hidden items-center gap-1.5 text-[11px] text-slate-500 sm:inline-flex">
              <Clock3 className="h-3.5 w-3.5" />
              最近扫描 {formatTime(lastScanAt)}
            </span>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void handleRefresh()}
              loading={refreshing}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              刷新
            </Button>
          </>
        }
      />

      {servicesError && !services ? (
        <div className="panel">
          <ErrorState
            message={servicesError}
            onRetry={() => {
              void refreshAll();
              void loadEvents();
            }}
          />
        </div>
      ) : servicesLoading && !services ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {Array.from({ length: 4 }).map((_, index) => (
              <Skeleton key={index} className="h-[92px] w-full" />
            ))}
          </div>
          <Skeleton className="h-[300px] w-full" />
        </div>
      ) : (
        <>
          {items.length === 0 ? (
            <Card className="mb-4 overflow-hidden">
              <EmptyState
                icon={Radar}
                title="还没有登记服务，DevHub 正在扫描本机端口"
                description="可以前往 Discovery 认领正在运行的开发服务，或手动登记一个 Managed Service。扫描结果只作为候选，不会自动执行任何命令。"
                action={
                  <div className="flex flex-wrap items-center justify-center gap-2">
                    <Link
                      to="/discovery"
                      className="inline-flex h-8 items-center gap-1.5 rounded-md border border-accent/30 bg-accent/15 px-3 text-[13px] font-medium text-accent-soft transition hover:bg-accent/25"
                    >
                      <Radar className="h-3.5 w-3.5" />
                      前往 Discovery
                    </Link>
                    <Link
                      to="/services"
                      className="inline-flex h-8 items-center gap-1.5 rounded-md border border-white/10 bg-white/[0.05] px-3 text-[13px] text-slate-200 transition hover:bg-white/[0.09]"
                    >
                      <Server className="h-3.5 w-3.5" />
                      新建服务
                    </Link>
                  </div>
                }
              />
            </Card>
          ) : null}

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              icon={Server}
              label="Running Services"
              value={String(running.length)}
              hint={`已登记 ${items.length} 个服务`}
              tone="cyan"
            />
            <StatCard
              icon={Network}
              label="Active Ports"
              value={String(activePorts)}
              hint="已登记运行服务的唯一监听端点"
              tone="violet"
            />
            <StatCard
              icon={Cpu}
              label="CPU Usage"
              value={formatPercent(totals.cpu)}
              hint="运行服务合计 · 按逻辑核归一化"
              tone="cyan"
            />
            <StatCard
              icon={MemoryStick}
              label="Memory Usage"
              value={formatBytes(totals.memory)}
              hint="进程树 RSS 合计"
              tone="violet"
            />
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader
                title="System Network"
                description="整机上传 / 下载吞吐，不归属到单个服务"
                actions={
                  <div className="flex items-center gap-4 text-[11px] font-mono">
                    <span className="flex items-center gap-1.5 text-accent-soft">
                      <ArrowDownRight className="h-3.5 w-3.5" />
                      {formatBps(system.download_bps)}
                    </span>
                    <span className="flex items-center gap-1.5 text-violet-soft">
                      <ArrowUpRight className="h-3.5 w-3.5" />
                      {formatBps(system.upload_bps)}
                    </span>
                  </div>
                }
              />
              <CardBody className="pb-3 pt-2">
                <NetworkChart
                  uploadBps={system.upload_bps}
                  downloadBps={system.download_bps}
                  sampledAt={system.sampled_at}
                />
                <div className="mt-1 flex items-center gap-4 text-[10px] text-slate-600">
                  <span className="flex items-center gap-1">
                    <span className="h-1.5 w-4 rounded-full bg-accent" />
                    下载
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-1.5 w-4 rounded-full bg-violet" />
                    上传
                  </span>
                  <span className="ml-auto">
                    {connected ? "WebSocket 实时推送" : "等待 WebSocket 连接"}
                  </span>
                </div>
              </CardBody>
            </Card>

            <Card className="flex min-h-[300px] flex-col">
              <CardHeader
                title="最近活动"
                description="启动、停止、认领与异常事件"
                actions={<Badge variant="muted">{events.length}</Badge>}
              />
              <div className="min-h-0 flex-1 overflow-y-auto px-4 py-2">
                {eventsError ? (
                  <ErrorState message={eventsError} onRetry={() => void loadEvents()} />
                ) : events.length ? (
                  <ul className="space-y-1">
                    {events.map((event) => (
                      <EventRow key={event.id} event={event} />
                    ))}
                  </ul>
                ) : (
                  <EmptyState
                    icon={Activity}
                    title="暂无事件"
                    description="服务启动、停止、认领或异常时会在这里记录。"
                    className="py-8"
                  />
                )}
              </div>
            </Card>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <TopListCard
              title="CPU Top 5"
              icon={Cpu}
              entries={ranked.byCpu}
              valueFor={(metrics) => metrics?.cpu_percent ?? 0}
              formatValue={(value) => formatPercent(value)}
              barClass="bg-gradient-to-r from-accent/80 to-accent/30"
              emptyHint="运行中的服务会在这里按 CPU 排序。"
            />
            <TopListCard
              title="Memory Top 5"
              icon={MemoryStick}
              entries={ranked.byMemory}
              valueFor={(metrics) => metrics?.memory_rss_bytes ?? 0}
              formatValue={(value) => formatBytes(value)}
              barClass="bg-gradient-to-r from-violet/80 to-violet/25"
              emptyHint="运行中的服务会在这里按 RSS 内存排序。"
            />
          </div>
        </>
      )}
    </div>
  );
}

function StatCard({
  icon: Icon,
  label,
  value,
  hint,
  tone,
}: {
  icon: typeof Server;
  label: string;
  value: string;
  hint: string;
  tone: "cyan" | "violet";
}) {
  return (
    <Card className="relative overflow-hidden p-4">
      <div
        className={`absolute -right-6 -top-8 h-24 w-24 rounded-full blur-2xl ${
          tone === "cyan" ? "bg-accent/10" : "bg-violet/10"
        }`}
      />
      <div className="flex items-center justify-between">
        <span className="text-[11px] uppercase tracking-[0.12em] text-slate-500">
          {label}
        </span>
        <Icon className={tone === "cyan" ? "h-4 w-4 text-accent" : "h-4 w-4 text-violet-soft"} />
      </div>
      <p className="mt-2 font-mono text-2xl font-medium tracking-tight text-slate-100">
        {value}
      </p>
      <p className="mt-1 text-[11px] text-slate-500">{hint}</p>
    </Card>
  );
}

function EventRow({ event }: { event: EventView }) {
  const tone = (() => {
    if (
      event.event_type.includes("fail") ||
      event.event_type.includes("crash") ||
      event.event_type.includes("error") ||
      event.event_type.includes("identity_lost")
    ) {
      return "bg-rose-400";
    }
    if (
      event.event_type.includes("started") ||
      event.event_type.includes("claimed") ||
      event.event_type.includes("created") ||
      event.event_type.includes("recovered")
    ) {
      return "bg-emerald-400";
    }
    if (event.event_type.includes("stopped")) return "bg-slate-500";
    return "bg-accent";
  })();

  return (
    <li className="flex gap-2.5 border-b border-white/[0.04] py-2 last:border-0">
      <span className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${tone}`} />
      <div className="min-w-0 flex-1">
        <p className="truncate text-[11px] text-slate-300" title={event.message}>
          {event.message}
        </p>
        <p className="mt-0.5 flex items-center gap-2 text-[10px] text-slate-600">
          {event.service_name ? <span>{event.service_name}</span> : null}
          <span>{relativeTime(event.created_at)}</span>
        </p>
      </div>
    </li>
  );
}

type RankedEntry = { service: ServiceListItem; metrics: ServiceMetrics | null };

function TopListCard({
  title,
  icon: Icon,
  entries,
  valueFor,
  formatValue,
  barClass,
  emptyHint,
}: {
  title: string;
  icon: typeof Cpu;
  entries: RankedEntry[];
  valueFor: (metrics: ServiceMetrics | null) => number;
  formatValue: (value: number) => string;
  barClass: string;
  emptyHint: string;
}) {
  const max = Math.max(1, ...entries.map((entry) => valueFor(entry.metrics)));
  return (
    <Card>
      <CardHeader title={title} actions={<Icon className="h-4 w-4 text-slate-500" />} />
      <CardBody className="space-y-3 py-3">
        {entries.length ? (
          entries.map((entry, index) => {
            const value = valueFor(entry.metrics);
            const width = Math.min(100, Math.max(2, (value / max) * 100));
            return (
              <Link
                key={entry.service.id}
                to={`/services?service=${encodeURIComponent(entry.service.id)}`}
                className="block rounded-md px-1 py-0.5 transition hover:bg-white/[0.03]"
              >
                <div className="mb-1 flex items-center gap-2 text-[11px]">
                  <span className="w-4 font-mono text-slate-600">{index + 1}</span>
                  <span className="truncate text-slate-300">{entry.service.name}</span>
                  <StatusBadge status={entry.service.runtime.status} className="scale-90" />
                  <span className="ml-auto font-mono text-slate-400">
                    {formatValue(value)}
                  </span>
                </div>
                <div className="ml-6 h-1 overflow-hidden rounded-full bg-white/[0.05]">
                  <div className={`h-full rounded-full ${barClass}`} style={{ width: `${width}%` }} />
                </div>
              </Link>
            );
          })
        ) : (
          <p className="py-6 text-center text-[11px] text-slate-600">{emptyHint}</p>
        )}
      </CardBody>
    </Card>
  );
}
