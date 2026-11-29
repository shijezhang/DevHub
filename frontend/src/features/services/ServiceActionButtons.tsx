import { Play, RotateCw, Square } from "lucide-react";
import { useState } from "react";
import { api } from "@/api/client";
import type { ServiceListItem } from "@/api/types";
import { Button } from "@/components/ui/button";
import { useToast } from "@/context/ToastContext";
import {
  canRestartService,
  canStartService,
  canStopService,
  isServiceRunningLike,
} from "@/lib/service-state";
import { StopConfirmDialog } from "./StopConfirmDialog";

interface ServiceActionButtonsProps {
  service: ServiceListItem;
  onChanged: () => void;
  showLabels?: boolean;
  size?: "sm" | "default";
}

type PendingAction = "start" | "stop" | "restart" | null;

export function ServiceActionButtons({
  service,
  onChanged,
  showLabels = false,
  size = "sm",
}: ServiceActionButtonsProps) {
  const { toast } = useToast();
  const [pending, setPending] = useState<PendingAction>(null);
  const [confirmMode, setConfirmMode] = useState<"stop" | "restart" | null>(null);

  const status = service.runtime.status;
  const running = isServiceRunningLike(status);
  const configError = service.start_configuration_error;

  async function start() {
    setPending("start");
    try {
      const result = await api.startService(service.id);
      toast({ title: "服务已启动", description: result.message, variant: "success" });
      onChanged();
    } catch (error) {
      toast({
        title: "启动失败",
        description: error instanceof Error ? error.message : "操作失败",
        variant: "error",
      });
    } finally {
      setPending(null);
    }
  }

  async function stop() {
    if (service.management_mode === "ADOPTED" && running) {
      setConfirmMode("stop");
      return;
    }
    setPending("stop");
    try {
      const result = await api.stopService(service.id);
      toast({
        title: result.still_running ? "停止未完成" : "服务已停止",
        description: result.message,
        variant: result.still_running ? "info" : "success",
      });
      onChanged();
    } catch (error) {
      toast({
        title: "停止失败",
        description: error instanceof Error ? error.message : "操作失败",
        variant: "error",
      });
    } finally {
      setPending(null);
    }
  }

  async function restart() {
    if (service.management_mode === "ADOPTED" && running) {
      setConfirmMode("restart");
      return;
    }
    setPending("restart");
    try {
      const result = await api.restartService(service.id);
      toast({
        title: result.still_running ? "重启未完成" : "服务已重启",
        description: result.message,
        variant: result.still_running ? "info" : "success",
      });
      onChanged();
    } catch (error) {
      toast({
        title: "重启失败",
        description: error instanceof Error ? error.message : "操作失败",
        variant: "error",
      });
    } finally {
      setPending(null);
    }
  }

  const startDisabled = !canStartService(service);
  const stopDisabled = !canStopService(service);
  const restartDisabled = !canRestartService(service);
  const busy = pending !== null;
  const buttonVariant = showLabels ? "secondary" : "ghost";

  return (
    <>
      <div className="flex items-center gap-1">
        <Button
          variant={buttonVariant}
          size={size === "sm" ? "icon-sm" : "sm"}
          onClick={() => void start()}
          loading={pending === "start"}
          disabled={startDisabled || busy}
          title={
            configError ??
            (running ? "服务已在运行" : "启动服务")
          }
          aria-label="启动服务"
        >
          {pending !== "start" ? <Play className="h-3.5 w-3.5" /> : null}
          {showLabels ? "启动" : null}
        </Button>
        <Button
          variant={buttonVariant}
          size={size === "sm" ? "icon-sm" : "sm"}
          onClick={() => void stop()}
          loading={pending === "stop"}
          disabled={stopDisabled || busy}
          title={running ? "停止服务" : "服务未运行"}
          aria-label="停止服务"
        >
          {pending !== "stop" ? <Square className="h-3.5 w-3.5" /> : null}
          {showLabels ? "停止" : null}
        </Button>
        <Button
          variant={buttonVariant}
          size={size === "sm" ? "icon-sm" : "sm"}
          onClick={() => void restart()}
          loading={pending === "restart"}
          disabled={restartDisabled || busy}
          title={configError ?? (running ? "重启服务" : "服务未运行")}
          aria-label="重启服务"
        >
          {pending !== "restart" ? <RotateCw className="h-3.5 w-3.5" /> : null}
          {showLabels ? "重启" : null}
        </Button>
      </div>

      <StopConfirmDialog
        service={service}
        mode={confirmMode ?? "stop"}
        open={confirmMode !== null}
        onOpenChange={(open) => {
          if (!open) setConfirmMode(null);
        }}
        onCompleted={onChanged}
      />
    </>
  );
}
