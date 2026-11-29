import { describe, expect, it } from "vitest";
import type { ServiceListItem, ServiceStatus } from "@/api/types";
import {
  canDeleteService,
  canRestartService,
  canStartService,
  canStopService,
  serviceUptimeSeconds,
} from "@/lib/service-state";

function service(
  status: ServiceStatus,
  options: {
    configError?: string | null;
    startedAt?: string | null;
  } = {},
): ServiceListItem {
  return {
    id: `svc-${status}`,
    name: status,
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
      started_at: options.startedAt ?? null,
      last_exit_code: null,
      last_error: null,
      last_seen_at: null,
    },
    metrics: null,
    ports: [],
    uptime_seconds: null,
    start_configuration_error: options.configError ?? null,
  };
}

describe("service action rules", () => {
  it("starts only stopped or error services with a valid config", () => {
    expect(canStartService(service("STOPPED"))).toBe(true);
    expect(canStartService(service("ERROR"))).toBe(true);
    expect(canStartService(service("RUNNING"))).toBe(false);
    expect(canStartService(service("STARTING"))).toBe(false);
    expect(canStartService(service("STOPPING"))).toBe(false);
    expect(canStartService(service("UNKNOWN"))).toBe(false);
    expect(
      canStartService(service("STOPPED", { configError: "no command" })),
    ).toBe(false);
  });

  it("stops running-like services outside transitions", () => {
    expect(canStopService(service("RUNNING"))).toBe(true);
    expect(canStopService(service("UNKNOWN"))).toBe(true);
    expect(canStopService(service("STARTING"))).toBe(false);
    expect(canStopService(service("STOPPING"))).toBe(false);
    expect(canStopService(service("STOPPED"))).toBe(false);
  });

  it("restarts running-like services with a valid config", () => {
    expect(canRestartService(service("RUNNING"))).toBe(true);
    expect(canRestartService(service("UNKNOWN"))).toBe(true);
    expect(
      canRestartService(service("RUNNING", { configError: "no command" })),
    ).toBe(false);
    expect(canRestartService(service("ERROR"))).toBe(false);
  });

  it("deletes only inactive and verifiable states", () => {
    expect(canDeleteService(service("STOPPED"))).toBe(true);
    expect(canDeleteService(service("ERROR"))).toBe(true);
    expect(canDeleteService(service("RUNNING"))).toBe(false);
    expect(canDeleteService(service("STARTING"))).toBe(false);
    expect(canDeleteService(service("STOPPING"))).toBe(false);
    expect(canDeleteService(service("UNKNOWN"))).toBe(false);
  });
});

describe("service uptime", () => {
  it("returns seconds only for running services with a start time", () => {
    const now = Date.parse("2026-11-30T12:00:10Z");
    expect(
      serviceUptimeSeconds(
        service("RUNNING", { startedAt: "2026-11-30T12:00:00Z" }),
        now,
      ),
    ).toBe(10);
    expect(
      serviceUptimeSeconds(
        service("STOPPED", { startedAt: "2026-11-30T12:00:00Z" }),
        now,
      ),
    ).toBeNull();
    expect(serviceUptimeSeconds(service("RUNNING"), now)).toBeNull();
    expect(
      serviceUptimeSeconds(
        service("RUNNING", { startedAt: "not-a-date" }),
        now,
      ),
    ).toBeNull();
  });
});
