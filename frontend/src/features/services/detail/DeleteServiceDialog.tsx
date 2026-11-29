import { Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";

interface DeleteServiceDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  serviceName: string;
  deleting: boolean;
  onConfirm: () => void;
}

export function DeleteServiceDialog({
  open,
  onOpenChange,
  serviceName,
  deleting,
  onConfirm,
}: DeleteServiceDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader
          title={`删除“${serviceName}”？`}
          description="删除只移除 DevHub 中的登记信息和运行记录，不会终止任何系统进程。"
        />
        <div className="rounded-lg border border-amber-500/20 bg-amber-500/[0.05] p-3 text-[11px] leading-relaxed text-amber-200/80">
          正在运行的服务不能直接删除。请先停止服务，或保留登记继续管理。
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)} disabled={deleting}>
            取消
          </Button>
          <Button variant="destructive" loading={deleting} onClick={onConfirm}>
            <Trash2 className="h-3.5 w-3.5" />
            确认删除
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
