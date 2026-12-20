import { useEffect, useRef, useState } from "react";

// Opens a WebSocket to the notification-service and calls onEvent for every message.
// Reconnects automatically after 3 seconds if the connection drops.
export function useLiveEvents(token, onEvent) {
  const [connected, setConnected] = useState(false);
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => {
    if (!token) return undefined;
    let socket;
    let retry;
    let closedByUs = false;

    const open = () => {
      const protocol = window.location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(`${protocol}://${window.location.host}/ws?token=${encodeURIComponent(token)}`);
      socket.onopen = () => setConnected(true);
      socket.onmessage = (message) => {
        try {
          handler.current(JSON.parse(message.data));
        } catch {
          /* ignore malformed messages */
        }
      };
      socket.onclose = () => {
        setConnected(false);
        if (!closedByUs) retry = setTimeout(open, 3000);
      };
    };

    open();
    return () => {
      closedByUs = true;
      clearTimeout(retry);
      socket?.close();
    };
  }, [token]);

  return connected;
}
