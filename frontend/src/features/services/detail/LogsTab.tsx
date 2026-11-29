import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import type { LogResponse } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardBody } from "@/components/ui/card";
import { ErrorState, Skeleton } from "@/components/ui/feedback";
import { Select } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";

export function LogsTab({ serviceId }: { serviceId: string }) {
  const [logs, setLogs] = useState<LogResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [logLines, setLogLines] = useState(300);
  const [autoRefresh, setAutoRefresh] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await api.getLogs(serviceId, logLines);
      setLogs(response);
      setError(null);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "读取日志失败");
    } finally {
      setLoading(false);
    }
  }, [serviceId, logLines]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!autoRefresh) return;
    const timer = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(timer);
  }, [autoRefresh, load]);

  return (
    <div className="space-y-3">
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
        <Button variant="secondary" size="sm" onClick={() => void load()} loading={loading}>
          <RefreshCw className="h-3.5 w-3.5" />
          刷新
        </Button>
        <label className="ml-auto flex items-center gap-2 text-xs text-slate-500">
          <Switch checked={autoRefresh} onCheckedChange={setAutoRefresh} />
          每 3 秒自动刷新
        </label>
      </div>

      {error ? (
        <ErrorState message={error} onRetry={() => void load()} />
      ) : logs && !logs.available ? (
        <div className="rounded-lg border border-amber-500/20 bg-amber-500/[0.05] p-4 text-xs leading-relaxed text-amber-200/80">
          {logs.note}
        </div>
      ) : loading && !logs ? (
        <Skeleton className="h-52 w-full" />
      ) : (
        <Card>
          <CardBody className="p-0">
            <pre className="max-h-[52vh] min-h-[180px] overflow-auto whitespace-pre-wrap break-words bg-ink-950/60 p-4 font-mono text-[11px] leading-relaxed text-slate-300">
              {logs?.lines.length ? logs.lines.join("\n") : logs?.note ?? "暂无日志。"}
            </pre>
          </CardBody>
        </Card>
      )}
      <p className="text-[11px] text-slate-600">
        仅 Managed 服务的 stdout/stderr 可被可靠采集；日志按大小轮转，读取时限制行数。
      </p>
    </div>
  );
}
