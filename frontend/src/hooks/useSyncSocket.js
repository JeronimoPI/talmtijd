import { useCallback, useEffect, useRef, useState } from "react";

// WebSocket with automatic reconnect and NTP-style clock offset estimation (min-RTT filter).
export function useSyncSocket({ url, onMessage, hello, enabled = true }) {
  const [connected, setConnected] = useState(false);
  const offsetRef = useRef(0);
  const accRef = useRef(null);
  const rttRef = useRef(null);
  const lastMsgRef = useRef(0);
  const wsRef = useRef(null);
  const onMsgRef = useRef(onMessage);
  const helloRef = useRef(hello);
  onMsgRef.current = onMessage;
  helloRef.current = hello;

  useEffect(() => {
    if (!enabled || !url) return undefined;
    let closed = false;
    let retry;
    let pingTimer;
    let samples = [];
    let pings = 0;

    const connect = () => {
      const ws = new WebSocket(url);
      wsRef.current = ws;
      const ping = () => {
        if (ws.readyState === 1) ws.send(JSON.stringify({ type: "ping", t0: Date.now() }));
        pings += 1;
        pingTimer = setTimeout(ping, pings < 8 ? 250 : 2000);
      };
      ws.onopen = () => {
        setConnected(true);
        lastMsgRef.current = Date.now();
        samples = [];
        pings = 0;
        ping();
        const h = helloRef.current?.();
        if (h) ws.send(JSON.stringify({ type: "hello", ...h }));
      };
      ws.onmessage = (ev) => {
        lastMsgRef.current = Date.now();
        const m = JSON.parse(ev.data);
        if (m.type === "pong") {
          const rtt = Date.now() - m.t0;
          samples.push({ rtt, off: m.ts - (m.t0 + rtt / 2) });
          if (samples.length > 12) samples.shift();
          const best = samples.reduce((a, b) => (a.rtt <= b.rtt ? a : b));
          offsetRef.current = best.off;
          rttRef.current = rtt;
          accRef.current = Math.round(best.rtt / 2);
          return;
        }
        onMsgRef.current?.(m);
      };
      ws.onclose = () => {
        setConnected(false);
        clearTimeout(pingTimer);
        if (!closed) retry = setTimeout(connect, 1000);
      };
      ws.onerror = () => ws.close();
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(retry);
      clearTimeout(pingTimer);
      wsRef.current?.close();
    };
  }, [url, enabled]);

  const send = useCallback((m) => {
    const ws = wsRef.current;
    if (ws?.readyState === 1) ws.send(JSON.stringify(m));
  }, []);

  return { connected, offsetRef, accRef, rttRef, lastMsgRef, send };
}

export function useNow(interval = 100) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), interval);
    return () => clearInterval(t);
  }, [interval]);
  return now;
}
