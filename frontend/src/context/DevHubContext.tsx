import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api } from "@/api/client";
import { RECONNECTED_EVENT, REALTIME_EVENTS } from "@/api/events";
import type {
  PortBinding,
  RealtimeEvent,
  ServiceListItem,
  ServiceMetrics,
  SystemMetrics,
} from "@/api/types";

type Listener = (event: RealtimeEvent) => void;

interface DevHubContextValue {
  connected: boolean;
  services: ServiceListItem[] | null;
  servicesLoading: boolean;
  servicesError: string | null;
  metrics: Record<string, ServiceMetrics | null>;
  system: SystemMetrics;
  lastScanAt: string | null;
  refreshServices: () => Promise<void>;
  refreshSummary: () => Promise<void>;
  refreshAll: () => Promise<void>;
  subscribe: (listener: Listener) => () => void;
  metricFor: (service: ServiceListItem) => ServiceMetrics | null;
}

const DevHubContext = createContext<DevHubContextValue | null>(null);

const EMPTY_SYSTEM: SystemMetrics = {
  upload_bps: 0,
  download_bps: 0,
  sampled_at: null,
};

function websocketUrl(): string {
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  return `${protocol}://${window.location.host}/api/v1/ws`;
}

export function DevHubProvider({ children }: { children: ReactNode }) {
  const [connected, setConnected] = useState(false);
  const [services, setServices] = useState<ServiceListItem[] | null>(null);
  const [servicesLoading, setServicesLoading] = useState(true);
  const [servicesError, setServicesError] = useState<string | null>(null);
  const [metrics, setMetrics] = useState<Record<string, ServiceMetrics | null>>({});
  const [system, setSystem] = useState<SystemMetrics>(EMPTY_SYSTEM);
  const [lastScanAt, setLastScanAt] = useState<string | null>(null);
  const listenersRef = useRef<Set<Listener>>(new Set());
  const refreshTimerRef = useRef<number | null>(null);

  const emit = useCallback((event: RealtimeEvent) => {
    for (const listener of listenersRef.current) {
      try {
        listener(event);
      } catch {
        // listener failures must not break the websocket loop
      }
    }
  }, []);

  const subscribe = useCallback((listener: Listener) => {
    listenersRef.current.add(listener);
    return () => {
      listenersRef.current.delete(listener);
    };
  }, []);

  const refreshServices = useCallback(async () => {
    try {
      const data = await api.listServices();
      setServices(data);
      setServicesError(null);
      setMetrics((current) => {
        const next = { ...current };
        for (const item of data) {
          next[item.id] = item.metrics ?? null;
        }
        return next;
      });
    } catch (error) {
      setServicesError(error instanceof Error ? error.message : "加载服务列表失败");
    } finally {
      setServicesLoading(false);
    }
  }, []);

  const refreshSummary = useCallback(async () => {
    try {
      const summary = await api.getSummary();
      setSystem({
        upload_bps: summary.upload_bps,
        download_bps: summary.download_bps,
        sampled_at: summary.sampled_at,
      });
      if (summary.last_scan_at) {
        setLastScanAt(summary.last_scan_at);
      }
    } catch {
      // summary is a best-effort seed; websocket updates keep it current
    }
  }, []);

  const refreshAll = useCallback(async () => {
    await Promise.all([refreshServices(), refreshSummary()]);
  }, [refreshServices, refreshSummary]);

  const scheduleServiceRefresh = useCallback(() => {
    if (refreshTimerRef.current !== null) return;
    refreshTimerRef.current = window.setTimeout(() => {
      refreshTimerRef.current = null;
      void refreshServices();
    }, 350);
  }, [refreshServices]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    let disposed = false;
    let socket: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let attempt = 0;

    const connect = () => {
      if (disposed) return;
      socket = new WebSocket(websocketUrl());

      socket.onopen = () => {
        if (disposed) return;
        attempt = 0;
        setConnected(true);
        emit({
          type: RECONNECTED_EVENT,
          timestamp: new Date().toISOString(),
          data: {},
        });
        void refreshAll();
      };

      socket.onmessage = (message) => {
        let event: RealtimeEvent;
        try {
          event = JSON.parse(message.data as string) as RealtimeEvent;
        } catch {
          return;
        }
        if (event.type === REALTIME_EVENTS.metricsUpdate) {
          const data = event.data as unknown as ServiceMetrics & {
            service_id: string;
          };
          if (data.service_id) {
            const { service_id: serviceId, ...rest } = data;
            setMetrics((current) => ({ ...current, [serviceId]: rest }));
          }
        } else if (event.type === REALTIME_EVENTS.systemNetworkUpdated) {
          const data = event.data as unknown as {
            upload_bps: number;
            download_bps: number;
            sampled_at: string | null;
          };
          setSystem({
            upload_bps: data.upload_bps ?? 0,
            download_bps: data.download_bps ?? 0,
            sampled_at: data.sampled_at ?? null,
          });
        } else if (event.type === REALTIME_EVENTS.portSnapshotUpdated) {
          const data = event.data as {
            scanned_at?: string;
            services?: Record<string, PortBinding[]>;
          };
          if (data.scanned_at) setLastScanAt(data.scanned_at);
          if (data.services) {
            setServices((current) =>
              current
                ? current.map((item) => ({
                    ...item,
                    ports: data.services?.[item.id] ?? [],
                  }))
                : current,
            );
          }
        } else if (
          event.type === REALTIME_EVENTS.serviceStatusChanged ||
          event.type === REALTIME_EVENTS.serviceUpdated ||
          event.type === REALTIME_EVENTS.serviceDeleted
        ) {
          scheduleServiceRefresh();
        }
        emit(event);
      };

      socket.onclose = () => {
        if (disposed) return;
        setConnected(false);
        attempt += 1;
        const delay = Math.min(5000, 800 + attempt * 600);
        reconnectTimer = window.setTimeout(connect, delay);
      };

      socket.onerror = () => {
        socket?.close();
      };
    };

    connect();

    return () => {
      disposed = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (refreshTimerRef.current !== null) {
        window.clearTimeout(refreshTimerRef.current);
        refreshTimerRef.current = null;
      }
      socket?.close();
    };
  }, [emit, refreshAll, scheduleServiceRefresh]);

  useEffect(() => {
    if (connected) return;
    const timer = window.setInterval(() => {
      void refreshServices();
      void refreshSummary();
    }, 5000);
    return () => window.clearInterval(timer);
  }, [connected, refreshServices, refreshSummary]);

  const metricFor = useCallback(
    (service: ServiceListItem) =>
      Object.prototype.hasOwnProperty.call(metrics, service.id)
        ? metrics[service.id]
        : service.metrics,
    [metrics],
  );

  const value = useMemo<DevHubContextValue>(
    () => ({
      connected,
      services,
      servicesLoading,
      servicesError,
      metrics,
      system,
      lastScanAt,
      refreshServices,
      refreshSummary,
      refreshAll,
      subscribe,
      metricFor,
    }),
    [
      connected,
      services,
      servicesLoading,
      servicesError,
      metrics,
      system,
      lastScanAt,
      refreshServices,
      refreshSummary,
      refreshAll,
      subscribe,
      metricFor,
    ],
  );

  return <DevHubContext.Provider value={value}>{children}</DevHubContext.Provider>;
}

export function useDevHub(): DevHubContextValue {
  const context = useContext(DevHubContext);
  if (!context) {
    throw new Error("useDevHub must be used inside DevHubProvider");
  }
  return context;
}

export function useRealtimeEvent(
  types: string[],
  handler: (event: RealtimeEvent) => void,
): void {
  const { subscribe } = useDevHub();
  const handlerRef = useRef(handler);
  handlerRef.current = handler;
  const key = types.join("|");

  useEffect(() => {
    const listener = (event: RealtimeEvent) => {
      if (types.includes("*") || types.includes(event.type)) {
        handlerRef.current(event);
      }
    };
    return subscribe(listener);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [subscribe, key]);
}
