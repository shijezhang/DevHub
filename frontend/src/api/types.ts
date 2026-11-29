export const SERVICE_STATUSES = [
  "RUNNING",
  "STOPPED",
  "STARTING",
  "STOPPING",
  "ERROR",
  "UNKNOWN",
] as const;

export type ServiceStatus = (typeof SERVICE_STATUSES)[number];

export type ManagementMode = "MANAGED" | "ADOPTED";

export interface RuntimeView {
  status: ServiceStatus;
  pid: number | null;
  process_create_time: number | null;
  pgid: number | null;
  process_uid: number | null;
  started_at: string | null;
  last_exit_code: number | null;
  last_error: string | null;
  last_seen_at: string | null;
}

export interface ServiceMetrics {
  cpu_percent: number;
  memory_rss_bytes: number;
  process_count: number;
  connection_count: number;
  connections_limited: boolean;
  sampled_at: string | null;
}

export interface SystemMetrics {
  upload_bps: number;
  download_bps: number;
  sampled_at: string | null;
}

export interface PortBinding {
  protocol: string;
  local_address: string;
  port: number;
  pid: number | null;
  process_name: string | null;
  process_create_time: number | null;
  command: string | null;
  ppid: number | null;
  cwd: string | null;
  uid: number | null;
  is_devhub: boolean;
  service_id: string | null;
  service_name: string | null;
}

export interface ServiceListItem {
  id: string;
  name: string;
  description: string;
  category: string;
  tags: string[];
  management_mode: ManagementMode;
  auto_start: boolean;
  web_url: string | null;
  expected_ports: number[];
  project_path: string | null;
  working_directory: string | null;
  runtime: RuntimeView;
  metrics: ServiceMetrics | null;
  ports: PortBinding[];
  uptime_seconds: number | null;
  start_configuration_error: string | null;
}

export interface ServiceDetail extends ServiceListItem {
  command: string | null;
  health_check_url: string | null;
  env: Record<string, string>;
  env_keys: string[];
  secret_env_keys: string[];
  created_at: string;
  updated_at: string;
}

export interface ProcessNode {
  pid: number;
  ppid: number | null;
  name: string;
  cmdline: string;
  cpu_percent: number;
  memory_rss_bytes: number;
  ports: number[];
  create_time: number | null;
  depth: number;
}

export interface ServiceProcesses {
  service_id: string;
  processes: ProcessNode[];
}

export interface LogResponse {
  service_id: string;
  lines: string[];
  note: string | null;
  available: boolean;
}

export interface ActionResult {
  service_id: string;
  status: ServiceStatus;
  message: string;
  still_running: boolean;
}

export interface DiscoveryCandidate {
  id: string;
  name: string;
  pid: number;
  process_create_time: number;
  process_name: string;
  command: string;
  cwd: string | null;
  project_path: string | null;
  ports: number[];
  uid: number | null;
  ppid: number | null;
  discovered_at: string;
}

export interface DiscoveryResponse {
  candidates: DiscoveryCandidate[];
  other_ports: PortBinding[];
  scanned_at: string | null;
  scan_errors: string[];
  dev_directories: string[];
}

export interface PortsResponse {
  bindings: PortBinding[];
  scanned_at: string | null;
  errors: string[];
}

export interface ScanResponse {
  scanned_at: string;
  binding_count: number;
  errors: string[];
}

export interface SettingsRead {
  dev_directories: string[];
  scan_interval_seconds: number;
  sample_interval_seconds: number;
  log_max_mb: number;
  log_backup_count: number;
  data_dir: string;
  log_dir: string;
  version: string;
}

export interface SettingsUpdate {
  dev_directories?: string[];
  scan_interval_seconds?: number;
  sample_interval_seconds?: number;
  log_max_mb?: number;
  log_backup_count?: number;
}

export interface ServiceCreatePayload {
  name: string;
  description?: string;
  category?: string;
  tags?: string[];
  project_path?: string | null;
  working_directory?: string | null;
  command?: string | null;
  expected_ports?: number[];
  web_url?: string | null;
  health_check_url?: string | null;
  auto_start?: boolean;
  management_mode?: ManagementMode;
  env?: Record<string, string>;
  secret_env?: Record<string, string>;
}

export interface ServiceUpdatePayload {
  name?: string;
  description?: string;
  category?: string;
  tags?: string[];
  project_path?: string | null;
  working_directory?: string | null;
  command?: string | null;
  expected_ports?: number[];
  web_url?: string | null;
  health_check_url?: string | null;
  auto_start?: boolean;
  env?: Record<string, string>;
  secret_env?: Record<string, string>;
  secret_env_delete?: string[];
}

export interface DashboardSummary {
  running_services: number;
  registered_services: number;
  active_ports: number;
  total_cpu_percent: number;
  total_memory_rss_bytes: number;
  upload_bps: number;
  download_bps: number;
  last_scan_at: string | null;
  sampled_at: string | null;
}

export interface TopResourceEntry {
  service_id: string;
  name: string;
  status: ServiceStatus;
  management_mode: ManagementMode;
  cpu_percent: number;
  memory_rss_bytes: number;
}

export interface TopResources {
  cpu: TopResourceEntry[];
  memory: TopResourceEntry[];
}

export interface EventView {
  id: number;
  service_id: string | null;
  service_name: string | null;
  event_type: string;
  message: string;
  created_at: string;
}

export interface EventsResponse {
  events: EventView[];
}

export interface HealthCheckResult {
  url: string;
  ok: boolean;
  status_code: number | null;
  error: string | null;
  checked_at: string;
}

export interface ClaimPayload {
  name?: string;
  description?: string;
  category?: string;
  tags?: string[];
}

export interface StopPayload {
  confirm?: boolean;
  force?: boolean;
}

export interface RestartPayload {
  confirm?: boolean;
}

export interface RealtimeEvent {
  type: string;
  timestamp: string;
  data: Record<string, unknown>;
}
