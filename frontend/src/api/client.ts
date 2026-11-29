import type {
  ActionResult,
  ClaimPayload,
  DashboardSummary,
  DiscoveryResponse,
  EventsResponse,
  HealthCheckResult,
  LogResponse,
  PortsResponse,
  RestartPayload,
  ScanResponse,
  ServiceCreatePayload,
  ServiceDetail,
  ServiceListItem,
  ServiceProcesses,
  ServiceUpdatePayload,
  SettingsRead,
  SettingsUpdate,
  StopPayload,
  TopResources,
} from "./types";

const API_BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

function extractDetail(body: unknown): string {
  if (!body || typeof body !== "object") return "";
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (item && typeof item === "object") {
          const record = item as { loc?: unknown[]; msg?: string };
          const field = Array.isArray(record.loc) ? record.loc.slice(1).join(".") : "";
          return field ? `${field}: ${record.msg ?? ""}` : record.msg ?? "";
        }
        return String(item);
      })
      .filter(Boolean)
      .join("\n");
  }
  return "";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch (error) {
    throw new ApiError(
      error instanceof Error ? error.message : "无法连接到 DevHub 后端",
      0,
    );
  }
  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      body = null;
    }
    const message =
      extractDetail(body) || `请求失败（HTTP ${response.status}）`;
    const code =
      body && typeof body === "object"
        ? (body as { code?: string }).code
        : undefined;
    throw new ApiError(message, response.status, code);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  const text = await response.text();
  if (!text) return undefined as T;
  return JSON.parse(text) as T;
}

function jsonBody(value: unknown): BodyInit {
  return JSON.stringify(value);
}

export const api = {
  health: () =>
    request<{ status: string; version: string; pid: number; time: string }>(
      "/health",
    ),

  listServices: () => request<ServiceListItem[]>("/services"),
  createService: (payload: ServiceCreatePayload) =>
    request<ServiceDetail>("/services", { method: "POST", body: jsonBody(payload) }),
  getService: (id: string) => request<ServiceDetail>(`/services/${id}`),
  updateService: (id: string, payload: ServiceUpdatePayload) =>
    request<ServiceDetail>(`/services/${id}`, {
      method: "PATCH",
      body: jsonBody(payload),
    }),
  deleteService: (id: string) =>
    request<void>(`/services/${id}`, { method: "DELETE" }),
  startService: (id: string) =>
    request<ActionResult>(`/services/${id}/start`, { method: "POST" }),
  stopService: (id: string, payload: StopPayload = {}) =>
    request<ActionResult>(`/services/${id}/stop`, {
      method: "POST",
      body: jsonBody(payload),
    }),
  restartService: (id: string, payload: RestartPayload = {}) =>
    request<ActionResult>(`/services/${id}/restart`, {
      method: "POST",
      body: jsonBody(payload),
    }),
  getProcesses: (id: string) =>
    request<ServiceProcesses>(`/services/${id}/processes`),
  getLogs: (id: string, lines = 200) =>
    request<LogResponse>(`/services/${id}/logs?lines=${lines}`),
  checkHealth: (id: string) =>
    request<HealthCheckResult>(`/services/${id}/health-check`, { method: "POST" }),

  getCandidates: () => request<DiscoveryResponse>("/discovery/candidates"),
  claimCandidate: (id: string, payload: ClaimPayload = {}) =>
    request<ServiceDetail>(`/discovery/candidates/${id}/claim`, {
      method: "POST",
      body: jsonBody(payload),
    }),
  dismissCandidate: (id: string) =>
    request<void>(`/discovery/candidates/${id}/dismiss`, { method: "POST" }),
  scan: () => request<ScanResponse>("/discovery/scan", { method: "POST" }),
  getPorts: () => request<PortsResponse>("/ports/listening"),

  getSettings: () => request<SettingsRead>("/settings"),
  updateSettings: (payload: SettingsUpdate) =>
    request<SettingsRead>("/settings", {
      method: "PATCH",
      body: jsonBody(payload),
    }),

  getSummary: () => request<DashboardSummary>("/dashboard/summary"),
  getTopResources: () => request<TopResources>("/dashboard/top-resources"),
  getEvents: (limit = 20) =>
    request<EventsResponse>(`/dashboard/events?limit=${limit}`),
};
