import type { RuntimeView, ServiceListItem, ServiceStatus } from "@/api/types";

const RUNNING_LIKE: readonly ServiceStatus[] = ["RUNNING", "STARTING", "UNKNOWN"];
const TRANSITIONING: readonly ServiceStatus[] = ["STARTING", "STOPPING"];
const ACTIVE_FOR_DELETE: readonly ServiceStatus[] = [
  "RUNNING",
  "STARTING",
  "STOPPING",
  "UNKNOWN",
];

export function isServiceRunning(status: ServiceStatus): boolean {
  return status === "RUNNING";
}

export function isServiceRunningLike(status: ServiceStatus): boolean {
  return RUNNING_LIKE.includes(status);
}

export function isServiceTransitioning(status: ServiceStatus): boolean {
  return TRANSITIONING.includes(status);
}

export function canStartService(service: ServiceListItem): boolean {
  return (
    !isServiceRunningLike(service.runtime.status) &&
    !isServiceTransitioning(service.runtime.status) &&
    !service.start_configuration_error
  );
}

export function canStopService(service: ServiceListItem): boolean {
  return (
    isServiceRunningLike(service.runtime.status) &&
    !isServiceTransitioning(service.runtime.status)
  );
}

export function canRestartService(service: ServiceListItem): boolean {
  return canStopService(service) && !service.start_configuration_error;
}

export function canDeleteService(service: ServiceListItem): boolean {
  return !ACTIVE_FOR_DELETE.includes(service.runtime.status);
}

export function serviceUptimeSeconds(
  service: { runtime: Pick<RuntimeView, "status" | "started_at"> },
  now = Date.now(),
): number | null {
  if (service.runtime.status !== "RUNNING" || !service.runtime.started_at) {
    return null;
  }
  const started = new Date(service.runtime.started_at).getTime();
  if (Number.isNaN(started)) return null;
  return Math.max(0, (now - started) / 1000);
}
