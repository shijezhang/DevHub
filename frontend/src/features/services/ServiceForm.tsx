import { Plus, Trash2 } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import type {
  ServiceCreatePayload,
  ServiceDetail,
  ServiceUpdatePayload,
} from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { InlineError } from "@/components/ui/feedback";
import { Input, Label, Textarea } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { decodeTags, encodeTags, parsePortList } from "@/lib/utils";

type EnvRow = { key: string; value: string };
type SecretRow = { key: string; value: string };
type ExistingSecret = { key: string; value: string; remove: boolean };

const ENV_KEY_RE = /^[A-Za-z_][A-Za-z0-9_]*$/;

interface ServiceFormProps {
  mode: "create" | "edit";
  initial?: ServiceDetail | null;
  submitting: boolean;
  error?: string | null;
  onSubmit: (payload: ServiceCreatePayload | ServiceUpdatePayload) => void;
  onCancel?: () => void;
  submitLabel?: string;
}

export function ServiceForm({
  mode,
  initial,
  submitting,
  error,
  onSubmit,
  onCancel,
  submitLabel,
}: ServiceFormProps) {
  const [name, setName] = useState(initial?.name ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [category, setCategory] = useState(initial?.category ?? "");
  const [tags, setTags] = useState(initial ? encodeTags(initial.tags) : "");
  const [projectPath, setProjectPath] = useState(initial?.project_path ?? "");
  const [workdir, setWorkdir] = useState(initial?.working_directory ?? "");
  const [command, setCommand] = useState(initial?.command ?? "");
  const [expectedPorts, setExpectedPorts] = useState(
    initial ? initial.expected_ports.join(", ") : "",
  );
  const [webUrl, setWebUrl] = useState(initial?.web_url ?? "");
  const [healthUrl, setHealthUrl] = useState(initial?.health_check_url ?? "");
  const [autoStart, setAutoStart] = useState(initial?.auto_start ?? false);
  const [envRows, setEnvRows] = useState<EnvRow[]>(
    initial
      ? Object.entries(initial.env).map(([key, value]) => ({ key, value }))
      : [],
  );
  const [existingSecrets, setExistingSecrets] = useState<ExistingSecret[]>(
    initial
      ? initial.secret_env_keys.map((key) => ({ key, value: "", remove: false }))
      : [],
  );
  const [newSecrets, setNewSecrets] = useState<SecretRow[]>([]);
  const [localError, setLocalError] = useState<string | null>(null);

  const adopted = initial?.management_mode === "ADOPTED";
  const isEdit = mode === "edit";
  const autoStartDisabled = adopted;

  const availableNewSecretSlots = useMemo(
    () => newSecrets.length,
    [newSecrets.length],
  );

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setLocalError(null);

    if (!name.trim()) {
      setLocalError("服务名称不能为空。");
      return;
    }

    let ports: number[] = [];
    try {
      ports = parsePortList(expectedPorts);
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : "端口格式不正确");
      return;
    }

    if (webUrl && !/^https?:\/\/\S+$/.test(webUrl.trim())) {
      setLocalError("Web 地址必须以 http:// 或 https:// 开头。");
      return;
    }
    if (healthUrl && !/^https?:\/\/\S+$/.test(healthUrl.trim())) {
      setLocalError("健康检查地址必须以 http:// 或 https:// 开头。");
      return;
    }

    if (autoStart && !autoStartDisabled) {
      if (!command.trim() || !workdir.trim()) {
        setLocalError("开启自动启动前必须填写启动命令和工作目录。");
        return;
      }
    }

    const env: Record<string, string> = {};
    for (const row of envRows) {
      const key = row.key.trim();
      if (!key && !row.value) continue;
      if (!ENV_KEY_RE.test(key)) {
        setLocalError(`普通环境变量名称无效：${key || "(空)"}`);
        return;
      }
      if (key in env) {
        setLocalError(`普通环境变量重复：${key}`);
        return;
      }
      env[key] = row.value;
    }

    const secretValues: Record<string, string> = {};
    for (const row of existingSecrets) {
      if (!row.remove && row.value !== "") {
        secretValues[row.key] = row.value;
      }
    }
    for (const row of newSecrets) {
      const key = row.key.trim();
      if (!key && !row.value) continue;
      if (!ENV_KEY_RE.test(key)) {
        setLocalError(`敏感环境变量名称无效：${key || "(空)"}`);
        return;
      }
      if (row.value === "") {
        setLocalError(`敏感环境变量 ${key} 需要填写值。`);
        return;
      }
      secretValues[key] = row.value;
    }

    const payload: ServiceCreatePayload & ServiceUpdatePayload = {
      name: name.trim(),
      description: description.trim(),
      category: category.trim(),
      tags: decodeTags(tags),
      project_path: projectPath.trim() || null,
      working_directory: workdir.trim() || null,
      command: command.trim() || null,
      expected_ports: ports,
      web_url: webUrl.trim() || null,
      health_check_url: healthUrl.trim() || null,
      auto_start: autoStartDisabled ? false : autoStart,
      env,
      secret_env: secretValues,
    };

    if (isEdit) {
      payload.secret_env_delete = existingSecrets
        .filter((row) => row.remove)
        .map((row) => row.key);
      onSubmit(payload as ServiceUpdatePayload);
    } else {
      payload.management_mode = "MANAGED";
      onSubmit(payload as ServiceCreatePayload);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      {isEdit && initial ? (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-xs text-slate-500">
          <Badge variant={initial.management_mode === "MANAGED" ? "accent" : "violet"}>
            {initial.management_mode === "MANAGED" ? "Managed" : "Adopted"}
          </Badge>
          <span>
            {initial.management_mode === "MANAGED"
              ? "由 DevHub 启动和管理。"
              : "由外部终端启动并认领；停止时仍需二次确认。"}
          </span>
        </div>
      ) : (
        <p className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-xs text-slate-500">
          一个独立启动命令对应一个 Service；项目前后端请分别登记。
        </p>
      )}

      <section>
        <h3 className="mb-3 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">
          基本信息
        </h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <Label htmlFor="service-name">服务名称 *</Label>
            <Input
              id="service-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="例如 Agent Backend"
              maxLength={120}
              required
            />
          </div>
          <div className="sm:col-span-2">
            <Label htmlFor="service-description">描述</Label>
            <Textarea
              id="service-description"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="这个服务负责什么？"
              rows={2}
            />
          </div>
          <div>
            <Label htmlFor="service-category">分类</Label>
            <Input
              id="service-category"
              value={category}
              onChange={(event) => setCategory(event.target.value)}
              placeholder="例如 backend / frontend"
              maxLength={64}
            />
          </div>
          <div>
            <Label htmlFor="service-tags">标签（逗号分隔）</Label>
            <Input
              id="service-tags"
              value={tags}
              onChange={(event) => setTags(event.target.value)}
              placeholder="agent, api"
            />
          </div>
        </div>
      </section>

      <section>
        <h3 className="mb-3 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">
          启动配置
        </h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <Label htmlFor="service-project-path">项目路径</Label>
            <Input
              id="service-project-path"
              value={projectPath}
              onChange={(event) => setProjectPath(event.target.value)}
              placeholder="~/Projects/agent"
              className="font-mono text-xs"
            />
          </div>
          <div>
            <Label htmlFor="service-workdir">工作目录</Label>
            <Input
              id="service-workdir"
              value={workdir}
              onChange={(event) => setWorkdir(event.target.value)}
              placeholder="~/Projects/agent/backend"
              className="font-mono text-xs"
            />
          </div>
          <div className="sm:col-span-2">
            <Label htmlFor="service-command">启动命令</Label>
            <Textarea
              id="service-command"
              value={command}
              onChange={(event) => setCommand(event.target.value)}
              placeholder="uvicorn main:app --reload"
              className="min-h-[58px] font-mono text-xs"
              rows={2}
            />
            <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600">
              命令按 argv 解析执行，不支持管道、重定向和 &&。复杂启动逻辑请写成脚本，再用
              bash ./start.sh 之类的命令执行。
            </p>
          </div>
          <div>
            <Label htmlFor="service-ports">预期端口（逗号分隔）</Label>
            <Input
              id="service-ports"
              value={expectedPorts}
              onChange={(event) => setExpectedPorts(event.target.value)}
              placeholder="8000, 5173"
            />
            <p className="mt-1.5 text-[11px] text-slate-600">
              仅用于识别和冲突提示；实际端口以系统扫描结果为准。
            </p>
          </div>
          <div>
            <Label htmlFor="service-auto-start">随 DevHub 启动</Label>
            <div className="flex h-8 items-center gap-3">
              <Switch
                id="service-auto-start"
                checked={autoStart && !autoStartDisabled}
                onCheckedChange={setAutoStart}
                disabled={autoStartDisabled}
              />
              <span className="text-xs text-slate-500">
                {autoStartDisabled
                  ? "仅 Managed 服务支持自动启动"
                  : "默认关闭；需要完整启动配置"}
              </span>
            </div>
          </div>
        </div>
      </section>

      <section>
        <h3 className="mb-3 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">
          访问与健康检查
        </h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <Label htmlFor="service-web-url">Web 地址</Label>
            <Input
              id="service-web-url"
              value={webUrl}
              onChange={(event) => setWebUrl(event.target.value)}
              placeholder="http://127.0.0.1:8000"
              className="font-mono text-xs"
            />
          </div>
          <div>
            <Label htmlFor="service-health-url">健康检查地址（可选）</Label>
            <Input
              id="service-health-url"
              value={healthUrl}
              onChange={(event) => setHealthUrl(event.target.value)}
              placeholder="http://127.0.0.1:8000/health"
              className="font-mono text-xs"
            />
          </div>
        </div>
      </section>

      <section>
        <h3 className="mb-3 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">
          普通环境变量
        </h3>
        <div className="space-y-2">
          {envRows.map((row, index) => (
            <div key={index} className="flex items-start gap-2">
              <Input
                value={row.key}
                onChange={(event) => {
                  const next = [...envRows];
                  next[index] = { ...row, key: event.target.value };
                  setEnvRows(next);
                }}
                placeholder="KEY"
                className="w-2/5 font-mono text-xs"
                aria-label={`环境变量名称 ${index + 1}`}
              />
              <Input
                value={row.value}
                onChange={(event) => {
                  const next = [...envRows];
                  next[index] = { ...row, value: event.target.value };
                  setEnvRows(next);
                }}
                placeholder="value"
                className="flex-1 font-mono text-xs"
                aria-label={`环境变量值 ${index + 1}`}
              />
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                onClick={() => setEnvRows(envRows.filter((_, i) => i !== index))}
                aria-label="删除环境变量"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
            </div>
          ))}
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setEnvRows([...envRows, { key: "", value: "" }])}
          >
            <Plus className="h-3.5 w-3.5" />
            添加普通变量
          </Button>
        </div>
      </section>

      <section>
        <h3 className="mb-3 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">
          敏感环境变量
          <span className="normal-case tracking-normal text-slate-600">
            存入 macOS Keychain，不回显值
          </span>
        </h3>
        <div className="space-y-2">
          {existingSecrets.map((row, index) => (
            <div key={row.key} className="flex flex-wrap items-center gap-2">
              <span className="w-2/5 truncate font-mono text-xs text-slate-400">
                {row.key}
              </span>
              <Badge variant={row.remove ? "danger" : "success"}>
                {row.remove ? "将删除" : "已配置"}
              </Badge>
              <Input
                value={row.value}
                onChange={(event) => {
                  const next = [...existingSecrets];
                  next[index] = { ...row, value: event.target.value };
                  setExistingSecrets(next);
                }}
                placeholder="输入新值以覆盖（留空则不变）"
                className="flex-1 font-mono text-xs"
                disabled={row.remove}
                aria-label={`敏感变量 ${row.key} 的新值`}
              />
              <Button
                type="button"
                variant={row.remove ? "secondary" : "ghost"}
                size="icon-sm"
                onClick={() => {
                  const next = [...existingSecrets];
                  next[index] = { ...row, remove: !row.remove, value: "" };
                  setExistingSecrets(next);
                }}
                aria-label={row.remove ? "撤销删除" : "删除敏感变量"}
                title={row.remove ? "撤销删除" : "删除该敏感变量"}
              >
                {row.remove ? "撤销" : <Trash2 className="h-3.5 w-3.5" />}
              </Button>
            </div>
          ))}

          {newSecrets.map((row, index) => (
            <div key={`new-${index}`} className="flex items-start gap-2">
              <Input
                value={row.key}
                onChange={(event) => {
                  const next = [...newSecrets];
                  next[index] = { ...row, key: event.target.value };
                  setNewSecrets(next);
                }}
                placeholder="SECRET_KEY"
                className="w-2/5 font-mono text-xs"
                aria-label={`新敏感变量名称 ${index + 1}`}
              />
              <Input
                value={row.value}
                onChange={(event) => {
                  const next = [...newSecrets];
                  next[index] = { ...row, value: event.target.value };
                  setNewSecrets(next);
                }}
                placeholder="值"
                type="password"
                className="flex-1 font-mono text-xs"
                aria-label={`新敏感变量值 ${index + 1}`}
              />
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                onClick={() => setNewSecrets(newSecrets.filter((_, i) => i !== index))}
                aria-label="删除新敏感变量"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
            </div>
          ))}

          {availableNewSecretSlots === 0 ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setNewSecrets([...newSecrets, { key: "", value: "" }])}
            >
              <Plus className="h-3.5 w-3.5" />
              添加敏感变量
            </Button>
          ) : null}
        </div>
        <p className="mt-2 text-[11px] leading-relaxed text-slate-600">
          敏感变量只保存到 macOS Keychain；SQLite 仅记录变量名。Keychain
          不可用时保存会直接失败，不会降级为明文。
        </p>
      </section>

      <InlineError message={localError || error} />

      <div className="flex items-center justify-end gap-2 border-t border-white/[0.06] pt-4">
        {onCancel ? (
          <Button type="button" variant="ghost" onClick={onCancel}>
            取消
          </Button>
        ) : null}
        <Button type="submit" variant="primary" loading={submitting}>
          {submitLabel ?? (isEdit ? "保存配置" : "创建服务")}
        </Button>
      </div>
    </form>
  );
}
