import type { ManagementMode } from "@/api/types";
import { Badge } from "@/components/ui/badge";

export function ManagementModeBadge({ mode }: { mode: ManagementMode }) {
  return (
    <Badge variant={mode === "MANAGED" ? "accent" : "violet"}>
      {mode === "MANAGED" ? "Managed" : "Adopted"}
    </Badge>
  );
}
