import { useEffect, useState } from "react";

const SERVICES = ["auth", "inventory", "forecast", "donation", "matching", "routing", "notification"];

// Health of every service, refreshed every 10 s. Shows failures instead of hiding them.
export default function SystemStatus() {
  const [status, setStatus] = useState({});

  useEffect(() => {
    let cancelled = false;
    const check = async () => {
      const results = await Promise.all(SERVICES.map(async (name) => {
        try {
          const response = await fetch(`/api/health/${name}`, { signal: AbortSignal.timeout(4000) });
          return [name, response.ok ? { up: true, ...(await response.json()) } : { up: false }];
        } catch {
          return [name, { up: false }];
        }
      }));
      if (!cancelled) setStatus(Object.fromEntries(results));
    };
    check();
    const timer = setInterval(check, 10000);
    return () => { cancelled = true; clearInterval(timer); };
  }, []);

  return (
    <section className="card">
      <h3>System status</h3>
      <div className="status-grid">
        {SERVICES.map((name) => {
          const s = status[name];
          const note = !s ? "checking…" : !s.up ? "not responding"
            : s.outbox_waiting > 0 ? `${s.outbox_waiting} event${s.outbox_waiting > 1 ? "s" : ""} waiting for RabbitMQ`
            : s.travel_times ? s.travel_times
            : s.connections !== undefined ? `${s.connections} live connection${s.connections === 1 ? "" : "s"}`
            : "running";
          const level = !s ? "unknown" : !s.up ? "down" : s.outbox_waiting > 0 ? "warn" : "up";
          return (
            <div key={name} className={`status ${level}`}>
              <span className="dot" />
              <span><strong>{name}</strong><br /><span className="muted">{note}</span></span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
