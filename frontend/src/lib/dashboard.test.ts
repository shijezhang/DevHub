import { describe, expect, it } from "vitest";
import type {
  PortBinding,
  ServiceListItem,
  ServiceMetrics,
  ServiceStatus,
} from "@/api/types";
import {
  countActivePorts,
  rankServices,
  resourceTotals,
  runningServices,
} from "@/lib/dashboard";

function port(portNumber: number): PortBinding {
  return {
    protocol: "tcp",
    local_address: "127.0.0.1",
    port: portNumber,
    pid: 123,
    process_name: "node",
    process_create_time: null,
    command: null,
    ppid: null,
    cwd: null,
    uid: null,
    is_devhub: false,
    service_id: null,
    service_name: null,
  };
}

function service(
  id: string,
  status: ServiceStatus,
  options: {
    ports?: PortBinding[];
    metrics?: ServiceMetrics | null;
  } = {},
): ServiceListItem {
  return {
    id,
    name: id,
    description: "",
    category: "",
    tags: [],
    management_mode: "MANAGED",
    auto_start: false,
    web_url: null,
    expected_ports: [],
    project_path: null,
    working_directory: "/tmp",
    runtime: {
      status,
      pid: status === "STOPPED" ? null : 123,
      process_create_time: null,
      pgid: null,
      process_uid: null,
      started_at: null,
      last_exit_code: null,
      last_error: null,
      last_seen_at: null,
    },
    metrics: options.metrics ?? null,
    ports: options.ports ?? [],
    uptime_seconds: null,
    start_configuration_error: null,
  };
}

const metrics = (
  cpu: number,
  memory: number,
): ServiceMetrics => ({
  cpu_percent: cpu,
  memory_rss_bytes: memory,
  process_count: 1,
  connection_count: 0,
  connections_limited: false,
  sampled_at: null,
});

describe("dashboard selectors", () => {
  it("keeps only strictly running services", () => {
    const services = [
      service("running", "RUNNING"),
      service("stopped", "STOPPED"),
      service("unknown", "UNKNOWN"),
    ];
    expect(runningServices(services).map((item) => item.id)).toEqual(["running"]);
  });

  it("counts unique protocol/address/port endpoints", () => {
    const services = [
      service("a", "RUNNING", { ports: [port(8080), port(5173)] }),
      service("b", "RUNNING", { ports: [port(8080), port(3000)] }),
    ];
    expect(countActivePorts(services)).toBe(3);
  });

  it("sums metrics through the lookup", () => {
    const services = [
      service("a", "RUNNING", { metrics: metrics(4, 100) }),
      service("b", "RUNNING", { metrics: metrics(6, 200) }),
      service("c", "RUNNING"),
    ];
    const lookup = (item: ServiceListItem) => item.metrics;
    expect(resourceTotals(services, lookup)).toEqual({ cpu: 10, memory: 300 });
  });

  it("ranks only entries with metrics, descending and limited", () => {
    const services = [
      service("a", "RUNNING", { metrics: metrics(1, 100) }),
      service("b", "RUNNING", { metrics: metrics(9, 50) }),
      service("c", "RUNNING", { metrics: metrics(3, 300) }),
      service("d", "RUNNING"),
    ];
    const lookup = (item: ServiceListItem) => item.metrics;
    expect(rankServices(services, lookup, "cpu").map((entry) => entry.service.id)).toEqual([
      "b",
      "c",
      "a",
    ]);
    expect(
      rankServices(services, lookup, "memory", 2).map((entry) => entry.service.id),
    ).toEqual(["c", "a"]);
  });
});
