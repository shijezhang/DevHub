import { useEffect, useState, type FormEvent } from "react";
import type { ClaimPayload, DiscoveryCandidate } from "@/api/types";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import { InlineError } from "@/components/ui/feedback";
import { Input, Label, Textarea } from "@/components/ui/input";

interface ClaimDialogProps {
  candidate: DiscoveryCandidate | null;
  onOpenChange: (open: boolean) => void;
  onSubmit: (payload: ClaimPayload) => Promise<void>;
}

export function ClaimDialog({
  candidate,
  onOpenChange,
  onSubmit,
}: ClaimDialogProps) {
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
