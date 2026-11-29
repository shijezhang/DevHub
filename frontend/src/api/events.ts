/** WebSocket event names shared by the client; mirrors backend EVENT_TYPES. */
export const REALTIME_EVENTS = {
  metricsUpdate: "metrics.update",
  systemNetworkUpdated: "system.network_updated",
  serviceStatusChanged: "service.status_changed",
  serviceEventCreated: "service.event_created",
  serviceUpdated: "service.updated",
  serviceDeleted: "service.deleted",
  portSnapshotUpdated: "port.snapshot_updated",
  discoveryCandidateAdded: "discovery.candidate_added",
  discoveryCandidateRemoved: "discovery.candidate_removed",
  hello: "hello",
  pong: "pong",
} as const;

export const REALTIME_EVENT_TYPES = Object.values(REALTIME_EVENTS);

/** Client-only sentinel emitted after a successful reconnect. */
export const RECONNECTED_EVENT = "__reconnected";

export type RealtimeEventType =
  (typeof REALTIME_EVENTS)[keyof typeof REALTIME_EVENTS];
