import type { ServiceListItem, ServiceMetrics } from "@/api/types";
import { isServiceRunning } from "@/lib/service-state";

export interface RankedEntry {
  service: ServiceListItem;
  metrics: ServiceMetrics | null;
}

export type MetricLookup = (service: ServiceListItem) => ServiceMetrics | null;

export function runningServices(
  services: readonly ServiceListItem[],
): ServiceListItem[] {
  return services.filter((service) => isServiceRunning(service.runtime.status));
}

export function countActivePorts(services: readonly ServiceListItem[]): number {
  const ports = new Set<string>();
  for (const service of services) {
    for (const port of service.ports) {
      ports.add(`${port.protocol}:${port.local_address}:${port.port}`);
    }
  }
  return ports.size;
}

export function resourceTotals(
  services: readonly ServiceListItem[],
  metricFor: MetricLookup,
): { cpu: number; memory: number } {
  let cpu = 0;
  let memory = 0;
  for (const service of services) {
    const metrics = metricFor(service);
    cpu += metrics?.cpu_percent ?? 0;
    memory += metrics?.memory_rss_bytes ?? 0;
  }
  return { cpu, memory };
}

export function rankServices(
  services: readonly ServiceListItem[],
  metricFor: MetricLookup,
  key: "cpu" | "memory",
  limit = 5,
): RankedEntry[] {
  const valueOf = (metrics: ServiceMetrics | null) =>
    key === "cpu"
      ? (metrics?.cpu_percent ?? 0)
      : (metrics?.memory_rss_bytes ?? 0);
  return services
    .map((service) => ({ service, metrics: metricFor(service) }))
    .filter((entry) => entry.metrics !== null)
    .sort((a, b) => valueOf(b.metrics) - valueOf(a.metrics))
    .slice(0, limit);
}
