import { AlertTriangle, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/api/client";
import type { ServiceDetail, ServiceListItem } from "@/api/types";
import { ManagementModeBadge } from "@/components/management-mode-badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/feedback";
import { useToast } from "@/context/ToastContext";
import { endpoint } from "@/lib/utils";

interface StopConfirmDialogProps {
  service: ServiceListItem | null;
  mode: "stop" | "restart";
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCompleted: () => void;
}

export function StopConfirmDialog({
  service,
  mode,
  open,
  onOpenChange,
  onCompleted,
}: StopConfirmDialogProps) {
  const { toast } = useToast();
  const [detail, setDetail] = useState<ServiceDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [pending, setPending] = useState(false);
  const [stage, setStage] = useState<"confirm" | "still-running">("confirm");
  const [message, setMessage] = useState<string | null>(null);

  const serviceId = service?.id;

  useEffect(() => {
    if (!open || !serviceId) return;
    setStage("confirm");
    setMessage(null);
    setDetail(null);
    setLoading(true);
    let active = true;
    api
      .getService(serviceId)
      .then((data) => {
        if (active) setDetail(data);
      })
      .catch(() => {
        if (active) setDetail(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [open, serviceId]);

  if (!service) return null;

  const isRestart = mode === "restart";
  const ports = detail?.ports ?? service.ports;

  async function confirm() {
    if (!service) return;
    setPending(true);
    setMessage(null);
    try {
      if (isRestart) {
        const result = await api.restartService(service.id, { confirm: true });
        if (result.still_running) {
          setStage("still-running");
          setMessage(result.message);
          return;
        }
        toast({ title: "服务已重启", description: result.message, variant: "success" });
      } else {
        const result = await api.stopService(service.id, { confirm: true });
        if (result.still_running) {
          setStage("still-running");
          setMessage(result.message);
          return;
        }
        toast({ title: "已停止", description: result.message, variant: "success" });
      }
      onCompleted();
      onOpenChange(false);
    } catch (error) {
      toast({
        title: isRestart ? "重启失败" : "停止失败",
        description: error instanceof Error ? error.message : "操作失败",
        variant: "error",
      });
    } finally {
      setPending(false);
    }
  }

  async function forceStop() {
    if (!service) return;
    setPending(true);
    try {
      const result = await api.stopService(service.id, {
        confirm: true,
        force: true,
      });
      if (result.still_running) {
        setMessage(result.message);
        toast({ title: "强制终止失败", description: result.message, variant: "error" });
        return;
      }
      toast({
        title: "已强制终止",
        description: isRestart
          ? "外部进程已终止；请重新执行重启以使用保存的配置启动。"
          : result.message,
        variant: "success",
      });
      onCompleted();
      onOpenChange(false);
    } catch (error) {
      toast({
        title: "强制终止失败",
        description: error instanceof Error ? error.message : "操作失败",
        variant: "error",
      });
    } finally {
      setPending(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader
          title={isRestart ? "重启外部进程？" : "停止外部进程？"}
          description="这是用户认领的外部进程，DevHub 不会把它当作完全可接管的系统进程。"
        />

        {loading ? (
          <div className="space-y-2">
            <Skeleton className="h-4 w-2/3" />
            <Skeleton className="h-16 w-full" />
          </div>
        ) : (
          <div className="space-y-3">
            <div className="rounded-lg border border-white/[0.07] bg-ink-900/60 p-3 text-xs">
              <div className="flex items-center justify-between gap-3">
                <span className="font-medium text-slate-200">{service.name}</span>
                <ManagementModeBadge mode="ADOPTED" />
              </div>
              <dl className="mt-2 grid grid-cols-[64px_1fr] gap-x-3 gap-y-1.5 text-slate-500">
                <dt>PID</dt>
                <dd className="font-mono text-slate-300">{service.runtime.pid ?? "—"}</dd>
                <dt>端口</dt>
                <dd className="font-mono text-slate-300">
                  {ports.length
                    ? ports.map((port) => endpoint(port.local_address, port.port)).join(", ")
                    : "—"}
                </dd>
                <dt>命令</dt>
                <dd className="break-all font-mono text-[11px] leading-relaxed text-slate-300">
                  {detail?.command || "（无保存的启动命令）"}
                </dd>
              </dl>
            </div>

            <div className="flex gap-2 rounded-lg border border-amber-500/20 bg-amber-500/[0.06] p-3 text-[11px] leading-relaxed text-amber-200/80">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                DevHub 只向已校验 PID、创建时间、UID 和命令行的目标进程发送 SIGTERM；
                不会结束整个外部进程组，也不会自动升级为 SIGKILL。
                {isRestart
                  ? " 重启会先终止当前外部进程，再使用保存的配置启动新实例；若启动配置不完整将无法重启。"
                  : " 若进程 5 秒内未退出，可选择再次确认后强制终止。"}
              </div>
            </div>

            {stage === "still-running" && message ? (
              <div className="flex gap-2 rounded-lg border border-rose-500/25 bg-rose-500/[0.07] p-3 text-[11px] leading-relaxed text-rose-200/90">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  {message}
                  {isRestart
                    ? " 可先强制停止该外部进程，然后重新执行重启。"
                    : " 可再次确认后强制终止该进程。"}
                </div>
              </div>
            ) : null}
          </div>
        )}

        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)} disabled={pending}>
            取消
          </Button>
          {stage === "still-running" ? (
            <Button variant="destructive" loading={pending} onClick={() => void forceStop()}>
              强制终止（再次确认）
            </Button>
          ) : (
            <Button variant="destructive" loading={pending} onClick={() => void confirm()}>
              {isRestart ? "确认重启" : "确认停止"}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
