import {
  ChevronDown,
  ChevronRight,
  FolderGit2,
  Radar,
  RefreshCw,
  ScanLine,
  ShieldAlert,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { RECONNECTED_EVENT, REALTIME_EVENTS } from "@/api/events";
import type {
  ClaimPayload,
  DiscoveryCandidate,
  DiscoveryResponse,
} from "@/api/types";
import { PageHeader } from "@/components/layout/Layout";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { useDevHub, useRealtimeEvent } from "@/context/DevHubContext";
import { useToast } from "@/context/ToastContext";
import { useApiData } from "@/hooks/useApiData";
import { formatTime } from "@/lib/utils";
import { CandidateCard } from "./CandidateCard";
import { ClaimDialog } from "./ClaimDialog";
import { OtherPortsTable } from "./OtherPortsTable";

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
