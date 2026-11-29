import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  ExternalLink,
  HeartPulse,
  MemoryStick,
  Network,
  RefreshCw,
  Trash2,
  Waypoints,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import type {
  HealthCheckResult,
  LogResponse,
  ProcessNode,
  ServiceDetail,
  ServiceUpdatePayload,
} from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Select } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { StatusBadge } from "@/components/ui/status-badge";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useDevHub, useRealtimeEvent } from "@/context/DevHubContext";
import { useToast } from "@/context/ToastContext";
import { useApiData } from "@/hooks/useApiData";
import {
  endpoint,
  formatBytes,
  formatDateTime,
  formatPercent,
  formatUptime,
  relativeTime,
} from "@/lib/utils";
import { ServiceActionButtons } from "./ServiceActionButtons";
import { ServiceForm } from "./ServiceForm";

interface ServiceDetailDrawerProps {
  serviceId: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function ServiceDetailDrawer({
  serviceId,
  open,
  onOpenChange,
}: ServiceDetailDrawerProps) {
  const { services, metricFor, refreshServices } = useDevHub();
  const { toast } = useToast();
  const [tab, setTab] = useState("overview");
  const [processes, setProcesses] = useState<ProcessNode[]>([]);
  const [processesLoading, setProcessesLoading] = useState(false);
  const [processesError, setProcessesError] = useState<string | null>(null);
  const [logs, setLogs] = useState<LogResponse | null>(null);
  const [logsLoading, setLogsLoading] = useState(false);
  const [logsError, setLogsError] = useState<string | null>(null);
  const [logLines, setLogLines] = useState(300);
  const [autoRefreshLogs, setAutoRefreshLogs] = useState(false);
  const [health, setHealth] = useState<HealthCheckResult | null>(null);
  const [healthLoading, setHealthLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const detailState = useApiData<ServiceDetail | null>(
    () => (serviceId && open ? api.getService(serviceId) : Promise.resolve(null)),
    [serviceId, open],
  );
  const detail = detailState.data;
  const liveService = services?.find((item) => item.id === serviceId) ?? null;
  const display = liveService ?? detail;

  useEffect(() => {
    if (open) {
      setTab("overview");
      setHealth(null);
      setSaveError(null);
    }
  }, [open, serviceId]);

  useRealtimeEvent(["service.updated", "service.deleted"], (event) => {
    const changedId = (event.data as { service_id?: string }).service_id;
    if (!serviceId || changedId !== serviceId) return;
    if (event.type === "service.deleted") {
      onOpenChange(false);
    } else {
      detailState.refresh();
    }
  });

  const loadProcesses = useCallback(async () => {
    if (!serviceId) return;
    setProcessesLoading(true);
    try {
      const response = await api.getProcesses(serviceId);
      setProcesses(response.processes);
      setProcessesError(null);
    } catch (error) {
      setProcessesError(
        error instanceof Error ? error.message : "读取进程树失败",
      );
    } finally {
      setProcessesLoading(false);
    }
  }, [serviceId]);

  const loadLogs = useCallback(async () => {
    if (!serviceId) return;
    setLogsLoading(true);
    try {
      const response = await api.getLogs(serviceId, logLines);
      setLogs(response);
      setLogsError(null);
    } catch (error) {
      setLogsError(error instanceof Error ? error.message : "读取日志失败");
    } finally {
      setLogsLoading(false);
    }
  }, [serviceId, logLines]);

  useEffect(() => {
    if (!open || tab !== "processes") return;
    void loadProcesses();
    const timer = window.setInterval(() => void loadProcesses(), 5000);
    return () => window.clearInterval(timer);
  }, [open, tab, loadProcesses]);

  useEffect(() => {
    if (!open || tab !== "logs") return;
    void loadLogs();
    if (!autoRefreshLogs) return;
    const timer = window.setInterval(() => void loadLogs(), 3000);
    return () => window.clearInterval(timer);
  }, [open, tab, autoRefreshLogs, loadLogs]);

  if (!serviceId) {
    return (
      <Sheet open={open} onOpenChange={onOpenChange}>
        <SheetContent>
          <SheetTitle className="sr-only">服务详情</SheetTitle>
        </SheetContent>
      </Sheet>
    );
  }

  if (!display) {
    return (
      <Sheet open={open} onOpenChange={onOpenChange}>
        <SheetContent className="p-6">
          <SheetTitle className="sr-only">服务详情</SheetTitle>
          {detailState.error ? (
            <ErrorState
              message={detailState.error}
              onRetry={() => detailState.refresh()}
            />
          ) : (
            <div className="space-y-4">
              <Skeleton className="h-7 w-1/2" />
              <Skeleton className="h-4 w-2/3" />
              <Skeleton className="h-40 w-full" />
            </div>
          )}
        </SheetContent>
      </Sheet>
    );
  }

  const metrics = liveService ? metricFor(liveService) : detail?.metrics ?? null;
  const runtime = liveService?.runtime ?? detail?.runtime;
  const ports = liveService?.ports ?? detail?.ports ?? [];
  const status = runtime?.status ?? "UNKNOWN";
  const running =
    status === "RUNNING" || status === "STARTING" || status === "STOPPING";
  const uptime = (() => {
    if (!runtime?.started_at || status !== "RUNNING") return null;
    const start = new Date(runtime.started_at).getTime();
    if (Number.isNaN(start)) return null;
    return Math.max(0, (Date.now() - start) / 1000);
  })();

  async function handleUpdate(payload: ServiceUpdatePayload) {
    if (!serviceId) return;
    setSaving(true);
    setSaveError(null);
    try {
      await api.updateService(serviceId, payload);
      toast({ title: "配置已保存", variant: "success" });
      detailState.refresh();
      await refreshServices();
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    if (!serviceId) return;
    setDeleting(true);
    try {
      await api.deleteService(serviceId);
      toast({ title: "服务登记已删除", variant: "success" });
      setDeleteOpen(false);
      onOpenChange(false);
      await refreshServices();
    } catch (error) {
      toast({
        title: "删除失败",
        description: error instanceof Error ? error.message : "操作失败",
        variant: "error",
      });
    } finally {
      setDeleting(false);
    }
  }

  async function runHealthCheck() {
    if (!serviceId) return;
    setHealthLoading(true);
    try {
      const result = await api.checkHealth(serviceId);
      setHealth(result);
    } catch (error) {
      toast({
        title: "健康检查失败",
        description: error instanceof Error ? error.message : "请求失败",
        variant: "error",
      });
    } finally {
      setHealthLoading(false);
    }
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="bg-ink-900/95">
        <div className="border-b border-white/[0.06] px-5 pb-4 pt-5 pr-14">
          <div className="flex flex-wrap items-center gap-2">
            <SheetTitle>{display.name}</SheetTitle>
            <StatusBadge status={status} />
            <Badge variant={display.management_mode === "MANAGED" ? "accent" : "violet"}>
              {display.management_mode === "MANAGED" ? "Managed" : "Adopted"}
            </Badge>
            {display.auto_start ? <Badge variant="muted">自动启动</Badge> : null}
          </div>
          <SheetDescription className="mt-1">
            {display.description || display.category || "服务详情"}
          </SheetDescription>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <ServiceActionButtons
              service={display}
              onChanged={() => {
                void refreshServices();
                detailState.refresh();
              }}
              showLabels
              size="sm"
            />
            {display.web_url ? (
              <Button
                variant="ghost"
                size="sm"
                onClick={() =>
                  window.open(display.web_url as string, "_blank", "noopener,noreferrer")
                }
              >
                <ExternalLink className="h-3.5 w-3.5" />
                打开 Web
              </Button>
            ) : null}
            <Button
              variant="ghost"
              size="sm"
              className="ml-auto text-rose-300 hover:bg-rose-500/10 hover:text-rose-200"
              onClick={() => setDeleteOpen(true)}
              disabled={running}
              title={running ? "运行中的服务不能删除，请先停止" : "删除服务登记"}
            >
              <Trash2 className="h-3.5 w-3.5" />
              删除
            </Button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4">
          <Tabs value={tab} onValueChange={setTab}>
            <TabsList>
              <TabsTrigger value="overview">Overview</TabsTrigger>
              <TabsTrigger value="processes">Processes</TabsTrigger>
              <TabsTrigger value="configuration">Configuration</TabsTrigger>
              <TabsTrigger value="logs">Logs</TabsTrigger>
            </TabsList>

            <TabsContent value="overview" className="space-y-4">
              {display.start_configuration_error ? (
                <div className="flex gap-2 rounded-lg border border-amber-500/20 bg-amber-500/[0.05] p-3 text-[11px] leading-relaxed text-amber-200/80">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <div>
                    <span className="font-medium">启动配置不完整：</span>
                    {display.start_configuration_error}。启动与重启按钮已禁用，请在 Configuration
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
                <CardHeader
                  title="监听端口"
                  description="来自系统实时扫描，而非预期端口"
                />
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
                        onClick={() => void runHealthCheck()}
                      >
                        <HeartPulse className="h-3.5 w-3.5" />
                        健康检查
                      </Button>
                    ) : null
                  }
                />
                <CardBody className="space-y-2 text-xs">
                  <InfoRow label="分类" value={display.category || "—"} />
                  <InfoRow
                    label="标签"
                    value={display.tags.length ? display.tags.join(", ") : "—"}
                  />
                  <InfoRow label="项目路径" value={display.project_path || "—"} mono />
                  <InfoRow
                    label="工作目录"
                    value={display.working_directory || "—"}
                    mono
                  />
                  <InfoRow
                    label="预期端口"
                    value={
                      display.expected_ports.length
                        ? display.expected_ports.join(", ")
                        : "—"
                    }
                    mono
                  />
                  <InfoRow label="Web 地址" value={display.web_url || "—"} mono />
                  <InfoRow
                    label="健康检查"
                    value={detail?.health_check_url || "—"}
                    mono
                  />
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
            </TabsContent>

            <TabsContent value="processes">
              <Card>
                <CardHeader
                  title="进程树"
                  description={`${processes.length} 个可确认进程`}
                  actions={
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => void loadProcesses()}
                      loading={processesLoading}
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      刷新
                    </Button>
                  }
                />
                {processesError ? (
                  <ErrorState message={processesError} onRetry={() => void loadProcesses()} />
                ) : processesLoading && !processes.length ? (
                  <CardBody className="space-y-2">
                    <Skeleton className="h-6 w-full" />
                    <Skeleton className="h-6 w-full" />
                    <Skeleton className="h-6 w-2/3" />
                  </CardBody>
                ) : processes.length ? (
                  <div className="overflow-x-auto">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>进程</th>
                          <th>PID</th>
                          <th>PPID</th>
                          <th>CPU</th>
                          <th>内存</th>
                          <th>端口</th>
                          <th>命令行</th>
                        </tr>
                      </thead>
                      <tbody>
                        {processes.map((proc) => (
                          <tr key={`${proc.pid}-${proc.create_time}`}>
                            <td>
                              <span
                                className="inline-flex items-center gap-1.5"
                                style={{ paddingLeft: proc.depth * 14 }}
                              >
                                {proc.depth > 0 ? (
                                  <span className="text-slate-600">└</span>
                                ) : null}
                                <span className="text-slate-300">{proc.name || "—"}</span>
                              </span>
                            </td>
                            <td className="font-mono text-[11px] text-slate-400">{proc.pid}</td>
                            <td className="font-mono text-[11px] text-slate-500">
                              {proc.ppid ?? "—"}
                            </td>
                            <td className="font-mono text-[11px]">{formatPercent(proc.cpu_percent)}</td>
                            <td className="font-mono text-[11px]">{formatBytes(proc.memory_rss_bytes)}</td>
                            <td className="font-mono text-[11px]">
                              {proc.ports.length ? proc.ports.join(", ") : "—"}
                            </td>
                            <td className="max-w-[260px] truncate font-mono text-[11px] text-slate-500" title={proc.cmdline}>
                              {proc.cmdline || "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <EmptyState
                    icon={Activity}
                    title="没有可读取的进程"
                    description="服务未运行，或当前用户无权读取其进程信息。"
                  />
                )}
              </Card>
            </TabsContent>

            <TabsContent value="configuration">
              {detail ? (
                <ServiceForm
                  key={`${detail.updated_at}-${detail.management_mode}`}
                  mode="edit"
                  initial={detail}
                  submitting={saving}
                  error={saveError}
                  onSubmit={(payload) => void handleUpdate(payload as ServiceUpdatePayload)}
                />
              ) : (
                <div className="space-y-2">
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-24 w-full" />
                  <Skeleton className="h-8 w-2/3" />
                </div>
              )}
            </TabsContent>

            <TabsContent value="logs" className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <Select
                  value={logLines}
                  onChange={(event) => setLogLines(Number(event.target.value))}
                  className="w-[130px]"
                  aria-label="日志行数"
                >
                  <option value={200}>最近 200 行</option>
                  <option value={500}>最近 500 行</option>
                  <option value={1000}>最近 1000 行</option>
                  <option value={2000}>最近 2000 行</option>
                </Select>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => void loadLogs()}
                  loading={logsLoading}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  刷新
                </Button>
                <label className="ml-auto flex items-center gap-2 text-xs text-slate-500">
                  <Switch checked={autoRefreshLogs} onCheckedChange={setAutoRefreshLogs} />
                  每 3 秒自动刷新
                </label>
              </div>

              {logsError ? (
                <ErrorState message={logsError} onRetry={() => void loadLogs()} />
              ) : logs && !logs.available ? (
                <div className="rounded-lg border border-amber-500/20 bg-amber-500/[0.05] p-4 text-xs leading-relaxed text-amber-200/80">
                  {logs.note}
                </div>
              ) : logsLoading && !logs ? (
                <Skeleton className="h-52 w-full" />
              ) : (
                <Card>
                  <CardBody className="p-0">
                    <pre className="max-h-[52vh] min-h-[180px] overflow-auto whitespace-pre-wrap break-words bg-ink-950/60 p-4 font-mono text-[11px] leading-relaxed text-slate-300">
                      {logs?.lines.length
                        ? logs.lines.join("\n")
                        : logs?.note ?? "暂无日志。"}
                    </pre>
                  </CardBody>
                </Card>
              )}
              <p className="text-[11px] text-slate-600">
                仅 Managed 服务的 stdout/stderr 可被可靠采集；日志按大小轮转，读取时限制行数。
              </p>
            </TabsContent>
          </Tabs>
        </div>

        <Dialog open={deleteOpen} onOpenChange={setDeleteOpen}>
          <DialogContent>
            <DialogHeader
              title={`删除“${display.name}”？`}
              description="删除只移除 DevHub 中的登记信息和运行记录，不会终止任何系统进程。"
            />
            <div className="rounded-lg border border-amber-500/20 bg-amber-500/[0.05] p-3 text-[11px] leading-relaxed text-amber-200/80">
              正在运行的服务不能直接删除。请先停止服务，或保留登记继续管理。
            </div>
            <DialogFooter>
              <Button variant="ghost" onClick={() => setDeleteOpen(false)} disabled={deleting}>
                取消
              </Button>
              <Button
                variant="destructive"
                loading={deleting}
                onClick={() => void handleDelete()}
              >
                <Trash2 className="h-3.5 w-3.5" />
                确认删除
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </SheetContent>
    </Sheet>
  );
}

function MetricTile({
  icon: Icon,
  label,
  value,
  hint,
}: {
  icon: typeof Cpu;
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <div className="rounded-lg border border-white/[0.07] bg-white/[0.025] px-3 py-2.5">
      <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
        <Icon className="h-3.5 w-3.5" />
        {label}
      </div>
      <p className="mt-1 font-mono text-base text-slate-100">{value}</p>
      {hint ? <p className="mt-0.5 text-[10px] text-slate-600">{hint}</p> : null}
    </div>
  );
}

function InfoRow({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: React.ReactNode;
  mono?: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-white/[0.04] py-1.5 last:border-0">
      <span className="shrink-0 text-[11px] text-slate-500">{label}</span>
      <span
        className={`min-w-0 break-all text-right text-[11px] text-slate-300 ${mono ? "font-mono" : ""}`}
      >
        {value}
      </span>
    </div>
  );
}
