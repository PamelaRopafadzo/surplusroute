import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { useLiveEvents } from "../useLiveEvents.js";
import SystemStatus from "./SystemStatus.jsx";

const EVENT_LABELS = {
  "surplus.detected": "Surplus alert",
  "surplus.cleared": "Alert cleared",
  "offer.created": "Offer published",
  "offer.matched": "Offer matched",
  "offer.cancelled": "Offer cancelled",
  "route.planned": "Route planned",
  "offer.claimed": "Offer claimed",
  "pickup.completed": "Pickup completed",
};

// Platform admin: who is on the platform, plus a live feed of the whole network.
export default function AdminDashboard({ token }) {
  const [orgs, setOrgs] = useState([]);
  const [users, setUsers] = useState([]);
  const [feed, setFeed] = useState([]);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    const [o, u] = await Promise.all([api("/admin/organisations", { token }), api("/admin/users", { token })]);
    setOrgs(o);
    setUsers(u);
  }, [token]);

  useEffect(() => {
    load().catch((e) => setMessage(e.message));
    const timer = setInterval(() => load().catch(() => {}), 15000);   // new sign-ups appear within 15 s
    return () => clearInterval(timer);
  }, [load]);

  const connected = useLiveEvents(token, (event) => {
    if (!EVENT_LABELS[event.event_type]) return;
    setFeed((current) => [{ ...event, at: new Date() }, ...current].slice(0, 15));
    load().catch(() => {});
  });

  const count = (type) => orgs.filter((o) => o.type === type).length;
  const stats = [
    { label: "Organisations", value: orgs.length },
    { label: "Users", value: users.length },
    { label: "Stores", value: count("store") },
    { label: "Charities", value: count("charity") },
  ];

  return (
    <main className="page">
      <div className="page-head">
        <div>
          <h2>Platform overview</h2>
          <p className="muted">Everyone on SurplusRoute and what is happening right now.</p>
        </div>
        <p className={connected ? "live on" : "live"}>{connected ? "● Live" : "○ Connecting…"}</p>
      </div>
      {message && <p className="alert">{message}</p>}

      <div className="stats">
        {stats.map((s) => (
          <div className="card stat" key={s.label}>
            <span className="stat-value">{s.value}</span>
            <span className="muted">{s.label}</span>
          </div>
        ))}
      </div>

      <SystemStatus />

      <div className="two-col">
        <section className="card">
          <h3>Organisations</h3>
          <table className="table">
            <thead><tr><th>Name</th><th>Type</th><th>Users</th></tr></thead>
            <tbody>
              {orgs.map((o) => (
                <tr key={o.id}><td>{o.name}</td><td><span className={`pill ${o.type}`}>{o.type}</span></td><td>{o.user_count}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="card">
          <h3>Live network feed</h3>
          {feed.length === 0 && <p className="muted">Events appear here as they happen.</p>}
          <ul className="list">
            {feed.map((e) => (
              <li key={e.event_id}>
                <strong>{EVENT_LABELS[e.event_type]}</strong>
                <span className="muted">
                  {e.event_type === "route.planned"
                    ? (e.data.stops?.length
                      ? `${e.data.charity_name || "Charity"} · ${e.data.stops.length} stop${e.data.stops.length > 1 ? "s" : ""} · ${Math.round(e.data.total_minutes || 0)} min`
                      : "all pickups collected, route cleared")
                    : e.data.product_name}{e.data.quantity ? ` · ${e.data.quantity} units` : ""}
                  {e.event_type === "offer.matched" && ` · to ${e.data.charity_ids?.length || "all"} ${e.data.charity_ids?.length === 1 ? "charity" : "charities"}`}
                  {" · "}{e.at.toLocaleTimeString()}
                </span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="card">
        <h3>Users</h3>
        <table className="table">
          <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Organisation</th><th>Joined</th></tr></thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{u.full_name}</td><td>{u.email}</td><td className="cap">{u.role.replace("_", " ")}</td>
                <td>{u.organisation_name}</td><td>{new Date(u.created_at).toLocaleDateString("en-GB")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}
