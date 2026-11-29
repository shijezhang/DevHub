import type { ServiceDetail, ServiceUpdatePayload } from "@/api/types";
import { Skeleton } from "@/components/ui/feedback";
import { ServiceForm } from "../ServiceForm";

interface ConfigurationTabProps {
  detail: ServiceDetail | null;
  saving: boolean;
  error: string | null;
  onSubmit: (payload: ServiceUpdatePayload) => void;
}

export function ConfigurationTab({
  detail,
  saving,
  error,
  onSubmit,
}: ConfigurationTabProps) {
  if (!detail) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-8 w-2/3" />
      </div>
    );
  }
  return (
    <ServiceForm
      key={`${detail.updated_at}-${detail.management_mode}`}
      mode="edit"
      initial={detail}
      submitting={saving}
      error={error}
      onSubmit={(payload) => onSubmit(payload as ServiceUpdatePayload)}
    />
  );
}
