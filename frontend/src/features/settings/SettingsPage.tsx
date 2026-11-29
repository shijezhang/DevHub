import {
  Database,
  FolderGit2,
  Info,
  Plus,
  Save,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { api } from "@/api/client";
import type { SettingsRead } from "@/api/types";
import { PageHeader } from "@/components/layout/Layout";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { ErrorState, InlineError, Skeleton } from "@/components/ui/feedback";
import { Input, Label } from "@/components/ui/input";
import { useToast } from "@/context/ToastContext";
import { useApiData } from "@/hooks/useApiData";

export function SettingsPage() {
  const { toast } = useToast();
  const { data, loading, error, refresh } = useApiData<SettingsRead>(
    () => api.getSettings(),
    [],
  );
  const [directories, setDirectories] = useState<string[]>([]);
  const [directoryInput, setDirectoryInput] = useState("");
  const [scanInterval, setScanInterval] = useState(3);
  const [sampleInterval, setSampleInterval] = useState(2);
  const [logMaxMb, setLogMaxMb] = useState(10);
  const [logBackups, setLogBackups] = useState(3);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!data) return;
    setDirectories(data.dev_directories);
    setScanInterval(data.scan_interval_seconds);
    setSampleInterval(data.sample_interval_seconds);
    setLogMaxMb(data.log_max_mb);
    setLogBackups(data.log_backup_count);
  }, [data]);

  const dirty = useMemo(() => {
    if (!data) return false;
    return (
      JSON.stringify(directories) !== JSON.stringify(data.dev_directories) ||
      scanInterval !== data.scan_interval_seconds ||
      sampleInterval !== data.sample_interval_seconds ||
      logMaxMb !== data.log_max_mb ||
      logBackups !== data.log_backup_count
    );
  }, [data, directories, scanInterval, sampleInterval, logMaxMb, logBackups]);

  function addDirectory() {
    const value = directoryInput.trim();
    if (!value) return;
    if (!value.startsWith("/") && !value.startsWith("~")) {
      setFormError("开发目录必须是绝对路径或以 ~ 开头。");
      return;
    }
    const normalized = value.replace(/\/+$/, "") || "/";
    if (directories.includes(normalized)) {
      setFormError("该目录已在列表中。");
      return;
    }
    setDirectories([...directories, normalized]);
    setDirectoryInput("");
    setFormError(null);
  }

  async function save() {
    setFormError(null);
    if (
      !Number.isFinite(scanInterval) ||
      scanInterval < 1 ||
      scanInterval > 60 ||
      !Number.isFinite(sampleInterval) ||
      sampleInterval < 1 ||
      sampleInterval > 60
    ) {
      setFormError("扫描和采样间隔必须在 1–60 秒之间。");
      return;
    }
    if (logMaxMb < 1 || logMaxMb > 100 || logBackups < 1 || logBackups > 10) {
      setFormError("日志大小必须在 1–100 MB，保留数量必须在 1–10 之间。");
      return;
    }
    setSaving(true);
    try {
      await api.updateSettings({
        dev_directories: directories,
        scan_interval_seconds: scanInterval,
        sample_interval_seconds: sampleInterval,
        log_max_mb: logMaxMb,
        log_backup_count: logBackups,
      });
      toast({ title: "设置已保存", variant: "success" });
      refresh();
    } catch (saveError) {
      setFormError(saveError instanceof Error ? saveError.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  if (error && !data) {
    return (
      <div>
        <PageHeader title="Settings" description="DevHub 的全局设置与数据位置。" />
        <div className="panel">
          <ErrorState message={error} onRetry={() => refresh()} />
        </div>
      </div>
    );
  }

  if (loading && !data) {
    return (
      <div>
        <PageHeader title="Settings" description="DevHub 的全局设置与数据位置。" />
        <div className="space-y-4">
          <Skeleton className="h-48 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="Settings"
        description="开发目录、扫描与采样频率、日志轮转配置。设置保存在本地 SQLite 中。"
        actions={
          <>
            {dirty ? <Badge variant="warning">未保存</Badge> : null}
            <Button
              variant="primary"
              size="sm"
              onClick={() => void save()}
              loading={saving}
              disabled={!dirty}
            >
              <Save className="h-3.5 w-3.5" />
              保存设置
            </Button>
          </>
        }
      />

      <div className="space-y-4">
        <Card>
          <CardHeader
            title="Development Directories"
            description="仅用于辅助识别候选服务；端口扫描始终是全局扫描，不会遍历这些目录之外的内容。"
          />
          <CardBody className="space-y-3">
            <div className="flex flex-wrap gap-2">
              <Input
                value={directoryInput}
                onChange={(event) => setDirectoryInput(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    addDirectory();
                  }
                }}
                placeholder="~/Projects 或 /Users/you/Code"
                className="min-w-[220px] flex-1 font-mono text-xs"
                aria-label="开发目录"
              />
              <Button variant="secondary" size="sm" onClick={addDirectory}>
                <Plus className="h-3.5 w-3.5" />
                添加目录
              </Button>
            </div>

            {directories.length ? (
              <ul className="space-y-1.5">
                {directories.map((directory) => (
                  <li
                    key={directory}
                    className="flex items-center gap-2 rounded-md border border-white/[0.06] bg-white/[0.02] px-3 py-2"
                  >
                    <FolderGit2 className="h-3.5 w-3.5 text-slate-500" />
                    <span className="min-w-0 flex-1 truncate font-mono text-xs text-slate-300">
                      {directory}
                    </span>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      onClick={() =>
                        setDirectories(directories.filter((item) => item !== directory))
                      }
                      aria-label={`移除 ${directory}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="rounded-md border border-dashed border-white/[0.07] px-3 py-4 text-center text-[11px] text-slate-600">
                尚未配置开发目录。候选会仅按命令行特征识别。
              </p>
            )}
            <p className="text-[11px] leading-relaxed text-slate-600">
              目录必须存在才有匹配意义；不存在的路径不会报错，但也不会匹配任何进程工作目录。
            </p>
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title="Scan & Monitoring"
            description="采样频率集中配置，所有模块共用同一份扫描快照。"
          />
          <CardBody className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="scan-interval">端口扫描间隔（秒）</Label>
              <Input
                id="scan-interval"
                type="number"
                min={1}
                max={60}
                step={1}
                value={scanInterval}
                onChange={(event) => setScanInterval(Number(event.target.value))}
              />
            </div>
            <div>
              <Label htmlFor="sample-interval">资源采样间隔（秒）</Label>
              <Input
                id="sample-interval"
                type="number"
                min={1}
                max={60}
                step={1}
                value={sampleInterval}
                onChange={(event) => setSampleInterval(Number(event.target.value))}
              />
            </div>
            <p className="text-[11px] leading-relaxed text-slate-600 sm:col-span-2">
              频率修改在下一轮调度时生效。默认端口扫描 3 秒、资源采样 2 秒；过高的频率会增加系统开销。
            </p>
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title="Logs"
            description="Managed 服务的 stdout/stderr 经独立 log pump 写入并轮转。"
          />
          <CardBody className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="log-max">单文件大小（MB）</Label>
              <Input
                id="log-max"
                type="number"
                min={1}
                max={100}
                value={logMaxMb}
                onChange={(event) => setLogMaxMb(Number(event.target.value))}
              />
            </div>
            <div>
              <Label htmlFor="log-backups">轮转保留数量</Label>
              <Input
                id="log-backups"
                type="number"
                min={1}
                max={10}
                value={logBackups}
                onChange={(event) => setLogBackups(Number(event.target.value))}
              />
            </div>
            <p className="text-[11px] leading-relaxed text-slate-600 sm:col-span-2">
              轮转参数在服务下次启动时应用；已在运行的服务保持启动时的参数。
            </p>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="About" description="本地运行信息与安全边界。" />
          <CardBody className="space-y-3 text-xs">
            <div className="grid gap-3 sm:grid-cols-2">
              <InfoBlock
                icon={Database}
                label="数据目录"
                value={data?.data_dir ?? "—"}
              />
              <InfoBlock icon={Database} label="日志目录" value={data?.log_dir ?? "—"} />
            </div>
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
              <Badge variant="accent">DevHub v{data?.version ?? "1.0.0"}</Badge>
              <Badge variant="muted">127.0.0.1 only</Badge>
              <span className="inline-flex items-center gap-1">
                <ShieldCheck className="h-3.5 w-3.5" />
                不使用 root / sudo，不开放远程访问
              </span>
            </div>
            <div className="flex gap-2 rounded-lg border border-white/[0.06] bg-white/[0.02] p-3 text-[11px] leading-relaxed text-slate-500">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
              <div>
                敏感环境变量保存在 macOS Keychain，SQLite 只存变量名。Developer
                Directory、扫描间隔等设置保存在应用数据目录下的 devhub.db 中；不会写入源码目录。
              </div>
            </div>
          </CardBody>
        </Card>
      </div>

      <InlineError message={formError} />
    </div>
  );
}

function InfoBlock({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof Database;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-md border border-white/[0.06] bg-white/[0.02] px-3 py-2">
      <p className="flex items-center gap-1.5 text-[11px] text-slate-500">
        <Icon className="h-3.5 w-3.5" />
        {label}
      </p>
      <p className="mt-1 break-all font-mono text-[11px] text-slate-300">{value}</p>
    </div>
  );
}
