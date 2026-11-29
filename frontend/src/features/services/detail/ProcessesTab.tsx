import { Activity, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import type { ProcessNode } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { formatBytes, formatPercent } from "@/lib/utils";

export function ProcessesTab({ serviceId }: { serviceId: string }) {
  const [processes, setProcesses] = useState<ProcessNode[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await api.getProcesses(serviceId);
      setProcesses(response.processes);
      setError(null);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "读取进程树失败");
    } finally {
      setLoading(false);
    }
  }, [serviceId]);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 5000);
    return () => window.clearInterval(timer);
  }, [load]);

  return (
    <Card>
      <CardHeader
        title="进程树"
        description={`${processes.length} 个可确认进程`}
        actions={
          <Button variant="ghost" size="sm" onClick={() => void load()} loading={loading}>
            <RefreshCw className="h-3.5 w-3.5" />
            刷新
          </Button>
        }
      />
      {error ? (
        <ErrorState message={error} onRetry={() => void load()} />
      ) : loading && !processes.length ? (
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
                      {proc.depth > 0 ? <span className="text-slate-600">└</span> : null}
                      <span className="text-slate-300">{proc.name || "—"}</span>
                    </span>
                  </td>
                  <td className="font-mono text-[11px] text-slate-400">{proc.pid}</td>
                  <td className="font-mono text-[11px] text-slate-500">
                    {proc.ppid ?? "—"}
                  </td>
                  <td className="font-mono text-[11px]">
                    {formatPercent(proc.cpu_percent)}
                  </td>
                  <td className="font-mono text-[11px]">
                    {formatBytes(proc.memory_rss_bytes)}
                  </td>
                  <td className="font-mono text-[11px]">
                    {proc.ports.length ? proc.ports.join(", ") : "—"}
                  </td>
                  <td
                    className="max-w-[260px] truncate font-mono text-[11px] text-slate-500"
                    title={proc.cmdline}
                  >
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
  );
}
