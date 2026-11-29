import { ExternalLink, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/api/client";
import { REALTIME_EVENTS } from "@/api/events";
import type {
  HealthCheckResult,
  ServiceDetail,
  ServiceUpdatePayload,
} from "@/api/types";
import { StatusBadge } from "@/components/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ErrorState, Skeleton } from "@/components/ui/feedback";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useDevHub, useRealtimeEvent } from "@/context/DevHubContext";
import { useToast } from "@/context/ToastContext";
import { useApiData } from "@/hooks/useApiData";
import { canDeleteService, serviceUptimeSeconds } from "@/lib/service-state";
import { ServiceActionButtons } from "./ServiceActionButtons";
import { ConfigurationTab } from "./detail/ConfigurationTab";
import { DeleteServiceDialog } from "./detail/DeleteServiceDialog";
import { LogsTab } from "./detail/LogsTab";
import { OverviewTab } from "./detail/OverviewTab";
import { ProcessesTab } from "./detail/ProcessesTab";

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

  useRealtimeEvent(
    [REALTIME_EVENTS.serviceUpdated, REALTIME_EVENTS.serviceDeleted],
    (event) => {
      const changedId = (event.data as { service_id?: string }).service_id;
      if (!serviceId || changedId !== serviceId) return;
      if (event.type === REALTIME_EVENTS.serviceDeleted) {
        onOpenChange(false);
      } else {
        detailState.refresh();
      }
    },
  );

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
  const uptime = serviceUptimeSeconds(display);
  const deletable = canDeleteService(display);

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
            <Badge
              variant={display.management_mode === "MANAGED" ? "accent" : "violet"}
            >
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
              disabled={!deletable}
              title={deletable ? "删除服务登记" : "运行中的服务不能删除，请先停止"}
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

            <TabsContent value="overview">
              <OverviewTab
                service={display}
                detail={detail}
                metrics={metrics}
                runtime={runtime}
                ports={ports}
                uptime={uptime}
                health={health}
                healthLoading={healthLoading}
                onHealthCheck={() => void runHealthCheck()}
              />
            </TabsContent>

            <TabsContent value="processes">
              <ProcessesTab serviceId={serviceId} />
            </TabsContent>

            <TabsContent value="configuration">
              <ConfigurationTab
                detail={detail}
                saving={saving}
                error={saveError}
                onSubmit={(payload) => void handleUpdate(payload)}
              />
            </TabsContent>

            <TabsContent value="logs">
              <LogsTab serviceId={serviceId} />
            </TabsContent>
          </Tabs>
        </div>

        <DeleteServiceDialog
          open={deleteOpen}
          onOpenChange={setDeleteOpen}
          serviceName={display.name}
          deleting={deleting}
          onConfirm={() => void handleDelete()}
        />
      </SheetContent>
    </Sheet>
  );
}
