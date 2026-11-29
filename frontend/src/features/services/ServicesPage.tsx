import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ExternalLink,
  Plus,
  RefreshCw,
  Search,
  Server,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "@/api/client";
import type {
  ServiceCreatePayload,
  ServiceListItem,
  ServiceMetrics,
} from "@/api/types";
import { PageHeader } from "@/components/layout/Layout";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
} from "@/components/ui/dialog";
import {
  EmptyState,
  ErrorState,
  Skeleton,
} from "@/components/ui/feedback";
import { Input, Select } from "@/components/ui/input";
import { StatusBadge, statusLabel } from "@/components/ui/status-badge";
import { useDevHub, useRealtimeEvent } from "@/context/DevHubContext";
import { useToast } from "@/context/ToastContext";
import {
  endpoint,
  formatBytes,
  formatPercent,
  formatUptime,
} from "@/lib/utils";
import { ServiceActionButtons } from "./ServiceActionButtons";
import { ServiceDetailDrawer } from "./ServiceDetailDrawer";
import { ServiceForm } from "./ServiceForm";

type SortKey = "name" | "cpu" | "memory" | "ports" | "status";
type SortDirection = "asc" | "desc";

const SORT_LABELS: Record<SortKey, string> = {
  name: "名称",
  cpu: "CPU",
  memory: "内存",
  ports: "端口",
  status: "状态",
};

function uptimeFor(service: ServiceListItem): number | null {
  if (service.runtime.status !== "RUNNING" || !service.runtime.started_at) {
    return null;
  }
  const started = new Date(service.runtime.started_at).getTime();
  if (Number.isNaN(started)) return null;
  return Math.max(0, (Date.now() - started) / 1000);
}

export function ServicesPage() {
  const { services, servicesLoading, servicesError, metricFor, refreshServices } =
    useDevHub();
  const { toast } = useToast();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedId = searchParams.get("service");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [sortKey, setSortKey] = useState<SortKey>("name");
  const [sortDirection, setSortDirection] = useState<SortDirection>("asc");
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const categories = useMemo(() => {
    const set = new Set<string>();
    for (const service of services ?? []) {
      if (service.category) set.add(service.category);
    }
    return Array.from(set).sort();
  }, [services]);

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    let items = (services ?? []).filter((service) => {
      if (statusFilter !== "ALL" && service.runtime.status !== statusFilter) {
        return false;
      }
      if (categoryFilter !== "ALL" && service.category !== categoryFilter) {
        return false;
      }
      if (!term) return true;
      return (
        service.name.toLowerCase().includes(term) ||
        service.description.toLowerCase().includes(term) ||
        service.category.toLowerCase().includes(term) ||
        service.tags.some((tag) => tag.toLowerCase().includes(term))
      );
    });

    const direction = sortDirection === "asc" ? 1 : -1;
    items = [...items].sort((a, b) => {
      let result = 0;
      if (sortKey === "name") {
        result = a.name.localeCompare(b.name, "zh-CN");
      } else if (sortKey === "status") {
        result = a.runtime.status.localeCompare(b.runtime.status);
      } else if (sortKey === "ports") {
        result =
          (a.ports[0]?.port ?? Number.MAX_SAFE_INTEGER) -
          (b.ports[0]?.port ?? Number.MAX_SAFE_INTEGER);
      } else {
        const aMetric = metricFor(a);
        const bMetric = metricFor(b);
        const aValue =
          sortKey === "cpu"
            ? aMetric?.cpu_percent ?? 0
            : aMetric?.memory_rss_bytes ?? 0;
        const bValue =
          sortKey === "cpu"
            ? bMetric?.cpu_percent ?? 0
            : bMetric?.memory_rss_bytes ?? 0;
        result = aValue - bValue;
      }
      return result * direction;
    });
    return items;
  }, [services, search, statusFilter, categoryFilter, sortKey, sortDirection, metricFor]);

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDirection((current) => (current === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDirection(key === "name" || key === "status" ? "asc" : "desc");
    }
  }

  function openService(serviceId: string) {
    const next = new URLSearchParams(searchParams);
    next.set("service", serviceId);
    setSearchParams(next, { replace: true });
  }

  function closeService() {
    const next = new URLSearchParams(searchParams);
    next.delete("service");
    setSearchParams(next, { replace: true });
  }

  useRealtimeEvent(["service.deleted"], (event) => {
    const deletedId = (event.data as { service_id?: string }).service_id;
    if (deletedId && deletedId === selectedId) {
      closeService();
    }
  });

  async function refresh() {
    setRefreshing(true);
    await refreshServices();
    setRefreshing(false);
  }

  async function handleCreate(payload: ServiceCreatePayload) {
    setCreating(true);
    setCreateError(null);
    try {
      const created = await api.createService(payload);
      toast({ title: "服务已创建", description: created.name, variant: "success" });
      setCreateOpen(false);
      await refreshServices();
      openService(created.id);
    } catch (error) {
      setCreateError(error instanceof Error ? error.message : "创建失败");
    } finally {
      setCreating(false);
    }
  }

  const hasServices = (services?.length ?? 0) > 0;
  const hasFilters =
    search.trim().length > 0 || statusFilter !== "ALL" || categoryFilter !== "ALL";

  return (
    <div>
      <PageHeader
        title="Services"
        description="每个独立启动命令对应一个 Service。启动、停止和资源数据均来自真实进程状态。"
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={() => void refresh()} loading={refreshing}>
              <RefreshCw className="h-3.5 w-3.5" />
              刷新
            </Button>
            <Button variant="primary" size="sm" onClick={() => setCreateOpen(true)}>
              <Plus className="h-3.5 w-3.5" />
              新建服务
            </Button>
          </>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-600" />
          <Input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索名称、描述、分类或标签"
            className="pl-8"
            aria-label="搜索服务"
          />
        </div>
        <Select
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
          className="w-[130px]"
          aria-label="按状态筛选"
        >
          <option value="ALL">全部状态</option>
          {(["RUNNING", "STOPPED", "ERROR", "STARTING", "STOPPING", "UNKNOWN"] as const).map(
            (status) => (
              <option key={status} value={status}>
                {statusLabel(status)}
              </option>
            ),
          )}
        </Select>
        <Select
          value={categoryFilter}
          onChange={(event) => setCategoryFilter(event.target.value)}
          className="w-[130px]"
          aria-label="按分类筛选"
        >
          <option value="ALL">全部分类</option>
          {categories.map((category) => (
            <option key={category} value={category}>
              {category}
            </option>
          ))}
        </Select>
        <div className="ml-auto flex items-center gap-2">
          <Select
            value={sortKey}
            onChange={(event) => setSortKey(event.target.value as SortKey)}
            className="w-[110px]"
            aria-label="排序字段"
          >
            {(Object.keys(SORT_LABELS) as SortKey[]).map((key) => (
              <option key={key} value={key}>
                按{SORT_LABELS[key]}
              </option>
            ))}
          </Select>
          <Button
            variant="ghost"
            size="icon"
            onClick={() => setSortDirection((current) => (current === "asc" ? "desc" : "asc"))}
            title={sortDirection === "asc" ? "升序" : "降序"}
            aria-label="切换排序方向"
          >
            {sortDirection === "asc" ? (
              <ArrowUp className="h-4 w-4" />
            ) : (
              <ArrowDown className="h-4 w-4" />
            )}
          </Button>
        </div>
      </div>

      {servicesError && !services ? (
        <div className="panel">
          <ErrorState message={servicesError} onRetry={() => void refresh()} />
        </div>
      ) : servicesLoading && !services ? (
        <div className="panel space-y-2 p-5">
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton key={index} className="h-9 w-full" />
          ))}
        </div>
      ) : !hasServices ? (
        <div className="panel">
          <EmptyState
            icon={Server}
            title="还没有登记任何服务"
            description="可以从 Discovery 认领本机正在运行的开发服务，或手动创建一个新的 Managed Service。"
            action={
              <div className="flex flex-wrap items-center justify-center gap-2">
                <Button variant="primary" size="sm" onClick={() => setCreateOpen(true)}>
                  <Plus className="h-3.5 w-3.5" />
                  新建服务
                </Button>
                <Button variant="secondary" size="sm" onClick={() => navigate("/discovery")}>
                  前往 Discovery
                </Button>
              </div>
            }
          />
        </div>
      ) : filtered.length === 0 ? (
        <div className="panel">
          <EmptyState
            title="没有匹配的服务"
            description="尝试调整搜索关键词或筛选条件。"
            action={
              hasFilters ? (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setSearch("");
                    setStatusFilter("ALL");
                    setCategoryFilter("ALL");
                  }}
                >
                  清除筛选
                </Button>
              ) : null
            }
          />
        </div>
      ) : (
        <div className="panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="data-table min-w-[980px]">
              <thead>
                <tr>
                  <SortableHeader
                    label="名称"
                    sortKey="name"
                    activeKey={sortKey}
                    direction={sortDirection}
                    onSort={toggleSort}
                  />
                  <SortableHeader
                    label="状态"
                    sortKey="status"
                    activeKey={sortKey}
                    direction={sortDirection}
                    onSort={toggleSort}
                  />
                  <th>模式</th>
                  <SortableHeader
                    label="端口"
                    sortKey="ports"
                    activeKey={sortKey}
                    direction={sortDirection}
                    onSort={toggleSort}
                  />
                  <th>PID</th>
                  <SortableHeader
                    label="CPU"
                    sortKey="cpu"
                    activeKey={sortKey}
                    direction={sortDirection}
                    onSort={toggleSort}
                  />
                  <SortableHeader
                    label="内存"
                    sortKey="memory"
                    activeKey={sortKey}
                    direction={sortDirection}
                    onSort={toggleSort}
                  />
                  <th>进程</th>
                  <th>连接</th>
                  <th>运行时长</th>
                  <th className="text-right">操作</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((service) => {
                  const metrics: ServiceMetrics | null = metricFor(service);
                  const uptime = uptimeFor(service);
                  return (
                    <tr key={service.id}>
                      <td>
                        <button
                          type="button"
                          className="group max-w-[240px] text-left"
                          onClick={() => openService(service.id)}
                        >
                          <span className="flex items-center gap-2">
                            <span className="truncate text-[13px] font-medium text-slate-200 group-hover:text-accent-soft">
                              {service.name}
                            </span>
                            {service.auto_start ? (
                              <Badge variant="muted" className="shrink-0">
                                AUTO
                              </Badge>
                            ) : null}
                          </span>
                          <span className="mt-0.5 block truncate text-[11px] text-slate-500">
                            {service.description || service.category || "—"}
                          </span>
                        </button>
                      </td>
                      <td>
                        <StatusBadge status={service.runtime.status} />
                      </td>
                      <td>
                        <Badge
                          variant={service.management_mode === "MANAGED" ? "accent" : "violet"}
                        >
                          {service.management_mode === "MANAGED" ? "Managed" : "Adopted"}
                        </Badge>
                      </td>
                      <td>
                        <div className="flex flex-wrap gap-1">
                          {service.ports.length ? (
                            service.ports.slice(0, 2).map((port) => (
                              <span
                                key={`${port.local_address}:${port.port}:${port.pid}`}
                                className="rounded border border-white/[0.07] bg-white/[0.03] px-1.5 py-0.5 font-mono text-[10px] text-slate-400"
                              >
                                {endpoint(port.local_address, port.port)}
                              </span>
                            ))
                          ) : (
                            <span className="text-slate-600">—</span>
                          )}
                          {service.ports.length > 2 ? (
                            <span className="text-[10px] text-slate-500">
                              +{service.ports.length - 2}
                            </span>
                          ) : null}
                        </div>
                      </td>
                      <td className="font-mono text-[11px] text-slate-400">
                        {service.runtime.pid ?? "—"}
                      </td>
                      <td className="font-mono text-[11px]">
                        {metrics ? formatPercent(metrics.cpu_percent) : "—"}
                      </td>
                      <td className="font-mono text-[11px]">
                        {metrics ? formatBytes(metrics.memory_rss_bytes) : "—"}
                      </td>
                      <td className="font-mono text-[11px]">
                        {metrics ? metrics.process_count : "—"}
                      </td>
                      <td className="font-mono text-[11px]">
                        {metrics
                          ? `${metrics.connection_count}${metrics.connections_limited ? "+" : ""}`
                          : "—"}
                      </td>
                      <td className="font-mono text-[11px] text-slate-400">
                        {formatUptime(uptime)}
                      </td>
                      <td>
                        <div className="flex items-center justify-end gap-1">
                          <ServiceActionButtons
                            service={service}
                            onChanged={() => void refreshServices()}
                          />
                          {service.web_url ? (
                            <Button
                              variant="ghost"
                              size="icon-sm"
                              onClick={() =>
                                window.open(
                                  service.web_url as string,
                                  "_blank",
                                  "noopener,noreferrer",
                                )
                              }
                              title="打开 Web 地址"
                              aria-label="打开 Web 地址"
                            >
                              <ExternalLink className="h-3.5 w-3.5" />
                            </Button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Dialog open={createOpen} onOpenChange={(open) => {
        setCreateOpen(open);
        if (!open) setCreateError(null);
      }}>
        <DialogContent wide>
          <DialogHeader
            title="新建服务"
            description="登记一个可独立启动、停止和监控的开发服务。"
          />
          <ServiceForm
            mode="create"
            submitting={creating}
            error={createError}
            onSubmit={(payload) => void handleCreate(payload as ServiceCreatePayload)}
            onCancel={() => setCreateOpen(false)}
          />
        </DialogContent>
      </Dialog>

      <ServiceDetailDrawer
        serviceId={selectedId}
        open={Boolean(selectedId)}
        onOpenChange={(open) => {
          if (!open) closeService();
        }}
      />
    </div>
  );
}

function SortableHeader({
  label,
  sortKey,
  activeKey,
  direction,
  onSort,
}: {
  label: string;
  sortKey: SortKey;
  activeKey: SortKey;
  direction: SortDirection;
  onSort: (key: SortKey) => void;
}) {
  const active = activeKey === sortKey;
  return (
    <th>
      <button
        type="button"
        onClick={() => onSort(sortKey)}
        className="inline-flex items-center gap-1 uppercase tracking-[0.08em] transition hover:text-slate-300"
      >
        {label}
        {active ? (
          direction === "asc" ? (
            <ArrowUp className="h-3 w-3 text-accent" />
          ) : (
            <ArrowDown className="h-3 w-3 text-accent" />
          )
        ) : (
          <ArrowUpDown className="h-3 w-3 opacity-40" />
        )}
      </button>
    </th>
  );
}
