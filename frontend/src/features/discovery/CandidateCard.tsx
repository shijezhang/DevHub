import type { DiscoveryCandidate } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { relativeTime } from "@/lib/utils";

interface CandidateCardProps {
  candidate: DiscoveryCandidate;
  dismissing: boolean;
  onClaim: () => void;
  onDismiss: () => void;
}

export function CandidateCard({
  candidate,
  dismissing,
  onClaim,
  onDismiss,
}: CandidateCardProps) {
  return (
    <Card className="flex flex-col p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-medium text-slate-100">{candidate.name}</h3>
        <Badge variant="violet">候选</Badge>
        <span className="ml-auto font-mono text-[11px] text-slate-500">
          PID {candidate.pid}
        </span>
      </div>

      <div className="mt-2 flex flex-wrap gap-1.5">
        {candidate.ports.map((port) => (
          <span
            key={port}
            className="rounded border border-accent/20 bg-accent/[0.06] px-1.5 py-0.5 font-mono text-[11px] text-accent-soft"
          >
            :{port}
          </span>
        ))}
        <span className="rounded border border-white/[0.07] bg-white/[0.03] px-1.5 py-0.5 text-[10px] text-slate-500">
          {candidate.process_name || "未知进程"}
        </span>
      </div>

      <dl className="mt-3 space-y-1.5 text-[11px]">
        <div className="flex gap-2">
          <dt className="w-14 shrink-0 text-slate-600">项目</dt>
          <dd
            className="min-w-0 truncate font-mono text-slate-400"
            title={candidate.project_path ?? ""}
          >
            {candidate.project_path || "未匹配开发目录"}
          </dd>
        </div>
        <div className="flex gap-2">
          <dt className="w-14 shrink-0 text-slate-600">工作目录</dt>
          <dd className="min-w-0 truncate font-mono text-slate-400" title={candidate.cwd ?? ""}>
            {candidate.cwd || "不可见"}
          </dd>
        </div>
        <div className="flex gap-2">
          <dt className="w-14 shrink-0 text-slate-600">命令</dt>
          <dd className="min-w-0 truncate font-mono text-slate-500" title={candidate.command}>
            {candidate.command || "—"}
          </dd>
        </div>
      </dl>

      <div className="mt-3 flex items-center gap-2 border-t border-white/[0.05] pt-3">
        <span className="text-[10px] text-slate-600">
          发现于 {relativeTime(candidate.discovered_at)}
        </span>
        <div className="ml-auto flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={onDismiss} loading={dismissing}>
            忽略
          </Button>
          <Button variant="primary" size="sm" onClick={onClaim}>
            认领
          </Button>
        </div>
      </div>
    </Card>
  );
}
