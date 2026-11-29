import {
  ChevronDown,
  ChevronRight,
  FolderGit2,
  Radar,
  RefreshCw,
  ScanLine,
  ShieldAlert,
  Terminal,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { RECONNECTED_EVENT, REALTIME_EVENTS } from "@/api/events";
import type {
  ClaimPayload,
  DiscoveryCandidate,
  DiscoveryResponse,
  PortBinding,
} from "@/api/types";
import { PageHeader } from "@/components/layout/Layout";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import {
  EmptyState,
  ErrorState,
  InlineError,
  Skeleton,
} from "@/components/ui/feedback";
import { Input, Label, Textarea } from "@/components/ui/input";
import { useDevHub, useRealtimeEvent } from "@/context/DevHubContext";
import { useToast } from "@/context/ToastContext";
import { useApiData } from "@/hooks/useApiData";
import { endpoint, formatTime, relativeTime } from "@/lib/utils";

export function DiscoveryPage() {
  const { refreshServices, lastScanAt } = useDevHub();
  const { toast } = useToast();
  const navigate = useNavigate();
  const {
    data,
    loading,
    refreshing,
    error,
    refresh,
  } = useApiData<DiscoveryResponse>(() => api.getCandidates(), []);
  const [scanning, setScanning] = useState(false);
  const [claimTarget, setClaimTarget] = useState<DiscoveryCandidate | null>(null);
  const [dismissing, setDismissing] = useState<string | null>(null);
  const [showOthers, setShowOthers] = useState(false);

  useRealtimeEvent(
    [
      REALTIME_EVENTS.portSnapshotUpdated,
      REALTIME_EVENTS.discoveryCandidateAdded,
      REALTIME_EVENTS.discoveryCandidateRemoved,
      REALTIME_EVENTS.serviceStatusChanged,
      RECONNECTED_EVENT,
    ],
    () => refresh(),
  );

  async function runScan() {
    setScanning(true);
    try {
      const result = await api.scan();
      toast({
        title: "扫描完成",
        description: `发现 ${result.binding_count} 个 TCP 监听端点。`,
        variant: "success",
      });
      refresh();
    } catch (scanError) {
      toast({
        title: "扫描失败",
        description: scanError instanceof Error ? scanError.message : "未知错误",
        variant: "error",
      });
    } finally {
      setScanning(false);
    }
  }

  async function dismiss(candidate: DiscoveryCandidate) {
    setDismissing(candidate.id);
    try {
      await api.dismissCandidate(candidate.id);
      toast({
        title: "已忽略本次候选",
        description: "仅当前 DevHub 会话内隐藏；重新扫描后不会再次出现该候选。",
      });
      refresh();
    } catch (dismissError) {
      toast({
        title: "忽略失败",
        description: dismissError instanceof Error ? dismissError.message : "未知错误",
        variant: "error",
      });
    } finally {
      setDismissing(null);
    }
  }

  async function handleClaim(payload: ClaimPayload) {
    if (!claimTarget) return;
    const created = await api.claimCandidate(claimTarget.id, payload);
    toast({
      title: "已认领服务",
      description: "外部进程已登记为 Adopted Service。",
      variant: "success",
    });
    setClaimTarget(null);
    refresh();
    await refreshServices();
    navigate(`/services?service=${encodeURIComponent(created.id)}`);
  }

  const candidates = data?.candidates ?? [];
  const others = data?.other_ports ?? [];

  return (
    <div>
      <PageHeader
        title="Discovery"
        description="全局扫描本机 TCP LISTEN 端口，并结合命令行与开发目录生成候选。候选必须由你手动认领。"
        actions={
          <>
            <span className="hidden text-[11px] text-slate-500 sm:inline">
              最近扫描 {formatTime(data?.scanned_at ?? lastScanAt)}
            </span>
            <Button variant="secondary" size="sm" onClick={() => refresh()} loading={refreshing}>
              <RefreshCw className="h-3.5 w-3.5" />
              刷新
            </Button>
            <Button variant="primary" size="sm" onClick={() => void runScan()} loading={scanning}>
              <ScanLine className="h-3.5 w-3.5" />
              立即扫描
            </Button>
          </>
        }
      />

      {data?.scan_errors.length ? (
        <div className="mb-4 flex gap-2 rounded-lg border border-amber-500/20 bg-amber-500/[0.05] p-3 text-[11px] leading-relaxed text-amber-200/80">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-medium text-amber-200/90">部分信息受 macOS 权限限制</p>
            {data.scan_errors.map((message) => (
              <p key={message}>{message}</p>
            ))}
          </div>
        </div>
      ) : null}

      {data && data.dev_directories.length === 0 ? (
        <div className="mb-4 flex flex-wrap items-center gap-2 rounded-lg border border-white/[0.07] bg-white/[0.02] p-3 text-[11px] text-slate-500">
          <FolderGit2 className="h-4 w-4 text-slate-500" />
          尚未配置开发目录。当前仅按命令行特征识别候选。
          <Link to="/settings" className="text-accent-soft hover:underline">
            前往 Settings 添加开发目录
          </Link>
        </div>
      ) : null}

      {error && !data ? (
        <div className="panel">
          <ErrorState message={error} onRetry={() => refresh()} />
        </div>
      ) : loading && !data ? (
        <div className="grid gap-3 lg:grid-cols-2">
          {Array.from({ length: 4 }).map((_, index) => (
            <Skeleton key={index} className="h-44 w-full" />
          ))}
        </div>
      ) : (
        <>
          <section>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-medium text-slate-200">
                <Radar className="h-4 w-4 text-accent" />
                潜在开发服务
                <Badge variant="accent">{candidates.length}</Badge>
              </h2>
            </div>

            {candidates.length ? (
              <div className="grid gap-3 lg:grid-cols-2">
                {candidates.map((candidate) => (
                  <CandidateCard
                    key={candidate.id}
                    candidate={candidate}
                    dismissing={dismissing === candidate.id}
                    onClaim={() => setClaimTarget(candidate)}
                    onDismiss={() => void dismiss(candidate)}
                  />
                ))}
              </div>
            ) : (
              <Card>
                <EmptyState
                  icon={Radar}
                  title="当前没有候选服务"
                  description="在本机启动一个开发服务后，DevHub 会自动扫描到它。你也可以立即触发一次扫描。扫描结果不会自动执行任何命令。"
                  action={
                    <Button variant="secondary" size="sm" onClick={() => void runScan()} loading={scanning}>
                      <ScanLine className="h-3.5 w-3.5" />
                      立即扫描
                    </Button>
                  }
                />
              </Card>
            )}
          </section>

          <section className="mt-5">
            <button
              type="button"
              onClick={() => setShowOthers((current) => !current)}
              className="flex w-full items-center gap-2 rounded-lg border border-white/[0.06] bg-white/[0.02] px-4 py-2.5 text-left text-xs text-slate-400 transition hover:bg-white/[0.04] hover:text-slate-200"
            >
              {showOthers ? (
                <ChevronDown className="h-3.5 w-3.5" />
              ) : (
                <ChevronRight className="h-3.5 w-3.5" />
              )}
              其他监听端口
              <Badge variant="muted">{others.length}</Badge>
              <span className="ml-auto text-[11px] text-slate-600">
                未被识别为个人开发服务；不会进入候选
              </span>
            </button>
            {showOthers ? <OtherPortsTable ports={others} /> : null}
          </section>
        </>
      )}

      <ClaimDialog
        candidate={claimTarget}
        onOpenChange={(open) => {
          if (!open) setClaimTarget(null);
        }}
        onSubmit={handleClaim}
      />
    </div>
  );
}

function CandidateCard({
  candidate,
  dismissing,
  onClaim,
  onDismiss,
}: {
  candidate: DiscoveryCandidate;
  dismissing: boolean;
  onClaim: () => void;
  onDismiss: () => void;
}) {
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
          <dd className="min-w-0 truncate font-mono text-slate-400" title={candidate.project_path ?? ""}>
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
          <dd
            className="min-w-0 truncate font-mono text-slate-500"
            title={candidate.command}
          >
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

function OtherPortsTable({ ports }: { ports: PortBinding[] }) {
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
                <td className="max-w-[360px] truncate font-mono text-[11px] text-slate-500" title={port.command ?? ""}>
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

function ClaimDialog({
  candidate,
  onOpenChange,
  onSubmit,
}: {
  candidate: DiscoveryCandidate | null;
  onOpenChange: (open: boolean) => void;
  onSubmit: (payload: ClaimPayload) => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("");
  const [tags, setTags] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    if (!candidate) return;
    setName(candidate.name);
    setDescription("");
    setCategory("");
    setTags("");
    setError(null);
  }, [candidate]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!candidate) return;
    if (!name.trim()) {
      setError("服务名称不能为空。");
      return;
    }
    setPending(true);
    setError(null);
    try {
      await onSubmit({
        name: name.trim(),
        description: description.trim() || undefined,
        category: category.trim() || undefined,
        tags: tags
          .split(/[,，]/)
          .map((tag) => tag.trim())
          .filter(Boolean),
      });
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "认领失败");
    } finally {
      setPending(false);
    }
  }

  return (
    <Dialog open={candidate !== null} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader
          title="认领候选服务"
          description="认领会登记一个 Adopted Service。DevHub 不会自动执行候选进程的命令。"
        />
        {candidate ? (
          <form onSubmit={(event) => void submit(event)} className="space-y-4">
            <div className="rounded-lg border border-white/[0.07] bg-ink-900/60 p-3 text-[11px] text-slate-500">
              <div className="flex flex-wrap gap-x-4 gap-y-1">
                <span>
                  PID <span className="font-mono text-slate-300">{candidate.pid}</span>
                </span>
                <span>
                  端口{" "}
                  <span className="font-mono text-slate-300">
                    {candidate.ports.length ? candidate.ports.join(", ") : "—"}
                  </span>
                </span>
              </div>
              <p className="mt-1 break-all font-mono text-slate-500">{candidate.command}</p>
            </div>

            <div>
              <Label htmlFor="claim-name">服务名称 *</Label>
              <Input
                id="claim-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={120}
                required
              />
            </div>
            <div>
              <Label htmlFor="claim-description">描述</Label>
              <Textarea
                id="claim-description"
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                rows={2}
              />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <Label htmlFor="claim-category">分类</Label>
                <Input
                  id="claim-category"
                  value={category}
                  onChange={(event) => setCategory(event.target.value)}
                  placeholder="backend"
                />
              </div>
              <div>
                <Label htmlFor="claim-tags">标签（逗号分隔）</Label>
                <Input
                  id="claim-tags"
                  value={tags}
                  onChange={(event) => setTags(event.target.value)}
                />
              </div>
            </div>

            <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] p-3 text-[11px] leading-relaxed text-slate-500">
              认领不会补齐启动命令。若之后希望通过 DevHub 重启，需要在服务配置中自行保存可执行的启动命令和工作目录。
            </div>

            <InlineError message={error} />

            <DialogFooter>
              <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
                取消
              </Button>
              <Button type="submit" variant="primary" loading={pending}>
                确认认领
              </Button>
            </DialogFooter>
          </form>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
