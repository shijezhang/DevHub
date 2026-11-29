import type { ServiceStatus } from "@/api/types";
import { cn } from "@/lib/utils";

const STATUS_CONFIG: Record<
  ServiceStatus,
  { label: string; className: string; dot: string }
> = {
  RUNNING: {
    label: "运行中",
    className: "border-emerald-500/25 bg-emerald-500/10 text-emerald-300",
    dot: "bg-emerald-400",
  },
  STOPPED: {
    label: "已停止",
    className: "border-white/10 bg-white/[0.04] text-slate-400",
    dot: "bg-slate-500",
  },
  STARTING: {
    label: "启动中",
    className: "border-amber-500/25 bg-amber-500/10 text-amber-300",
    dot: "bg-amber-400 animate-pulse",
  },
  STOPPING: {
    label: "停止中",
    className: "border-amber-500/25 bg-amber-500/10 text-amber-300",
    dot: "bg-amber-400 animate-pulse",
  },
  ERROR: {
    label: "异常",
    className: "border-rose-500/25 bg-rose-500/10 text-rose-300",
    dot: "bg-rose-400",
  },
  UNKNOWN: {
    label: "未知",
    className: "border-violet/25 bg-violet/10 text-violet-soft",
    dot: "bg-violet-soft",
  },
};

export function StatusBadge({
  status,
  className,
}: {
  status: ServiceStatus;
  className?: string;
}) {
  const config = STATUS_CONFIG[status] ?? STATUS_CONFIG.UNKNOWN;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium",
        config.className,
        className,
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", config.dot)} />
      {config.label}
    </span>
  );
}

export function statusLabel(status: ServiceStatus): string {
  return STATUS_CONFIG[status]?.label ?? status;
}
