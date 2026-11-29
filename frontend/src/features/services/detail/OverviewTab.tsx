import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  HeartPulse,
  MemoryStick,
  Network,
  Waypoints,
} from "lucide-react";
import type {
  HealthCheckResult,
  PortBinding,
  RuntimeView,
  ServiceDetail,
  ServiceListItem,
  ServiceMetrics,
} from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import {
  endpoint,
  formatBytes,
  formatDateTime,
  formatPercent,
  formatUptime,
  relativeTime,
} from "@/lib/utils";
import { InfoRow, MetricTile } from "./widgets";

interface OverviewTabProps {
  service: ServiceListItem;
  detail: ServiceDetail | null;
  metrics: ServiceMetrics | null;
  runtime: RuntimeView | undefined;
  ports: PortBinding[];
  uptime: number | null;
  health: HealthCheckResult | null;
  healthLoading: boolean;
  onHealthCheck: () => void;
}

export function OverviewTab({
  service,
  detail,
  metrics,
  runtime,
  ports,
  uptime,
  health,
  healthLoading,
  onHealthCheck,
}: OverviewTabProps) {
  return (
    <div className="space-y-4">
      {service.start_configuration_error ? (
        <div className="flex gap-2 rounded-lg border border-amber-500/20 bg-amber-500/[0.05] p-3 text-[11px] leading-relaxed text-amber-200/80">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <span className="font-medium">启动配置不完整：</span>
            {service.start_configuration_error}。启动与重启按钮已禁用，请在 Configuration
            中补齐。
          </div>
        </div>
      ) : null}

      <div className="grid grid-cols-2 gap-3">
        <MetricTile
          icon={Cpu}
          label="CPU"
          value={metrics ? formatPercent(metrics.cpu_percent) : "—"}
        />
        <MetricTile
          icon={MemoryStick}
          label="内存 RSS"
          value={metrics ? formatBytes(metrics.memory_rss_bytes) : "—"}
        />
        <MetricTile
          icon={Waypoints}
          label="进程数"
          value={metrics ? String(metrics.process_count) : "—"}
        />
        <MetricTile
          icon={Network}
          label="连接数"
          value={
            metrics
              ? `${metrics.connection_count}${metrics.connections_limited ? "+" : ""}`
              : "—"
          }
          hint={metrics?.connections_limited ? "受 macOS 权限限制" : undefined}
        />
      </div>

      <Card>
        <CardHeader title="运行信息" />
        <CardBody className="grid gap-x-6 gap-y-2 text-xs sm:grid-cols-2">
          <InfoRow label="PID" value={runtime?.pid ?? "—"} mono />
          <InfoRow label="PGID" value={runtime?.pgid ?? "—"} mono />
          <InfoRow label="运行时长" value={formatUptime(uptime)} />
          <InfoRow label="启动时间" value={formatDateTime(runtime?.started_at)} />
          <InfoRow label="最近退出码" value={runtime?.last_exit_code ?? "—"} mono />
          <InfoRow label="最近确认" value={relativeTime(runtime?.last_seen_at)} />
          {runtime?.last_error ? (
            <div className="sm:col-span-2">
              <p className="text-[11px] text-slate-500">最近错误</p>
              <p className="mt-1 whitespace-pre-wrap break-words rounded-md border border-rose-500/15 bg-rose-500/[0.05] px-2.5 py-2 text-[11px] leading-relaxed text-rose-200/90">
                {runtime.last_error}
              </p>
            </div>
          ) : null}
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="监听端口" description="来自系统实时扫描，而非预期端口" />
        <CardBody className="flex flex-wrap gap-2">
          {ports.length ? (
            ports.map((port) => (
              <span
                key={`${port.local_address}:${port.port}:${port.pid}`}
                className="rounded-md border border-white/[0.08] bg-white/[0.03] px-2 py-1 font-mono text-[11px] text-slate-300"
              >
                {endpoint(port.local_address, port.port)}
              </span>
            ))
          ) : (
            <p className="text-xs text-slate-500">当前没有检测到监听端口。</p>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title="配置摘要"
          actions={
            detail?.health_check_url ? (
              <Button
                variant="secondary"
                size="sm"
                loading={healthLoading}
                onClick={onHealthCheck}
              >
                <HeartPulse className="h-3.5 w-3.5" />
                健康检查
              </Button>
            ) : null
          }
        />
        <CardBody className="space-y-2 text-xs">
          <InfoRow label="分类" value={service.category || "—"} />
          <InfoRow
            label="标签"
            value={service.tags.length ? service.tags.join(", ") : "—"}
          />
          <InfoRow label="项目路径" value={service.project_path || "—"} mono />
          <InfoRow label="工作目录" value={service.working_directory || "—"} mono />
          <InfoRow
            label="预期端口"
            value={
              service.expected_ports.length
                ? service.expected_ports.join(", ")
                : "—"
            }
            mono
          />
          <InfoRow label="Web 地址" value={service.web_url || "—"} mono />
          <InfoRow label="健康检查" value={detail?.health_check_url || "—"} mono />
          {health ? (
            <div
              className={
                health.ok
                  ? "flex items-center gap-2 rounded-md border border-emerald-500/20 bg-emerald-500/[0.06] px-2.5 py-2 text-[11px] text-emerald-200"
                  : "flex items-center gap-2 rounded-md border border-rose-500/20 bg-rose-500/[0.06] px-2.5 py-2 text-[11px] text-rose-200"
              }
            >
              {health.ok ? (
                <CheckCircle2 className="h-3.5 w-3.5" />
              ) : (
                <AlertTriangle className="h-3.5 w-3.5" />
              )}
              {health.ok
                ? `HTTP ${health.status_code} · ${relativeTime(health.checked_at)}`
                : `检查失败：${health.error ?? `HTTP ${health.status_code}`}`}
            </div>
          ) : null}
        </CardBody>
      </Card>
    </div>
  );
}
