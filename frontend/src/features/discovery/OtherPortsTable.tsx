import { Terminal } from "lucide-react";
import type { PortBinding } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback";
import { endpoint } from "@/lib/utils";

export function OtherPortsTable({ ports }: { ports: PortBinding[] }) {
  if (!ports.length) {
    return (
      <Card className="mt-2">
        <EmptyState
          icon={Terminal}
          title="没有其他监听端口"
          description="当前扫描到的监听端口都属于已登记服务或候选服务。"
          className="py-8"
        />
      </Card>
    );
  }
  return (
    <Card className="mt-2 overflow-hidden">
      <CardHeader
        title="其他 TCP LISTEN"
        description="系统或其他用户的进程。DevHub 不会把它们加入候选。"
      />
      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>端点</th>
              <th>进程</th>
              <th>PID</th>
              <th>命令</th>
            </tr>
          </thead>
          <tbody>
            {ports.map((port) => (
              <tr key={`${port.local_address}:${port.port}:${port.pid}`}>
                <td className="font-mono text-[11px] text-slate-300">
                  {endpoint(port.local_address, port.port)}
                </td>
                <td>
                  <span className="flex items-center gap-2 text-[11px]">
                    {port.process_name || "—"}
                    {port.pid === null ? <Badge variant="muted">信息受限</Badge> : null}
                  </span>
                </td>
                <td className="font-mono text-[11px] text-slate-500">
                  {port.pid ?? "—"}
                </td>
                <td
                  className="max-w-[360px] truncate font-mono text-[11px] text-slate-500"
                  title={port.command ?? ""}
                >
                  {port.command || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
