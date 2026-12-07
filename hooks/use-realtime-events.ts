"use client";

import { useEffect, useRef } from "react";
import { API_BASE, getAuthToken } from "@/lib/api";

export interface RealtimeEventPayload {
  event_type: string;
  organization_id?: string;
  timestamp?: string;
  data?: Record<string, any>;
}

export function useRealtimeEvents(onEvent: (event: RealtimeEventPayload) => void, enabled = true) {
  const handlerRef = useRef(onEvent);
  handlerRef.current = onEvent;

  useEffect(() => {
    if (!enabled || typeof window === "undefined") return;
    const token = getAuthToken();
    if (!token) return;

    let timer: ReturnType<typeof setTimeout> | null = null;
    const isLocalHost =
      window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
    const es = new EventSource(`${API_BASE}/api/v1/events/stream?token=${encodeURIComponent(token)}`);
    let errorCount = 0;
    es.onmessage = (evt) => {
      errorCount = 0;
      try {
        const parsed = JSON.parse(evt.data);
        if (parsed.event_type === "connected") return;
        if (timer) clearTimeout(timer);
        timer = setTimeout(() => {
          handlerRef.current(parsed);
        }, 250);
      } catch {
        // ignore keepalive/invalid payload
      }
    };
    es.onerror = () => {
      errorCount += 1;
      // Serverless environments (e.g. Vercel) close long-lived SSE streams after function timeout
      if (!isLocalHost || errorCount >= 3) {
        es.close();
      }
    };
    return () => {
      if (timer) clearTimeout(timer);
      es.close();
    };
  }, [enabled]);
}
