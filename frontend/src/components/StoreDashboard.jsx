import { useCallback, useEffect, useState, useRef } from "react";
import { MapContainer, Marker, TileLayer, useMapEvents, CircleMarker } from "react-leaflet";
import { api } from "../api.js";
import { useLiveEvents } from "../useLiveEvents.js";
import SalesChart from "./SalesChart.jsx";

const WARSAW = [52.2297, 21.0122];
const tomorrow = () => new Date(Date.now() + 86400000).toISOString().slice(0, 10);

// Store view: surplus alerts (live) and publishing an alert as a donation offer.
export default function StoreDashboard({ token, user }) {
  const [alerts, setAlerts] = useState([]);
  const [offers, setOffers] = useState([]);
  const [categories, setCategories] = useState({});   // product_id -> category, from inventory-service
  const [draft, setDraft] = useState(null);
  const [pickup, setPickup] = useState(WARSAW);
  const [message, setMessage] = useState("");
  const [trends, setTrends] = useState([]);          // per product: sales history, forecast, trend (F4)
  const [selected, setSelected] = useState(null);
  const reloadTimer = useRef(null);

  const load = useCallback(async () => {
    const [a, o, p, t] = await Promise.all([
      api("/alerts?top=10", { token }), api("/offers", { token }), api("/products", { token }),
      api("/forecasts", { token }).catch(() => []),     // charts are optional: the rest works without them
    ]);
    setAlerts(a);
    setTrends(t);
    setSelected((current) => current ?? a[0]?.product_id ?? t[0]?.product_id ?? null);
    setOffers(o);
    setCategories(Object.fromEntries(p.map((product) => [product.id, product.category])));
  }, [token]);

  useEffect(() => {
    load().catch((e) => setMessage(e.message));
  }, [load]);

  const connected = useLiveEvents(token, (event) => {
    if (event.event_type === "surplus.detected") {
      setMessage(`Surplus alert: ${event.data.product_name} (risk ${Math.round(event.data.risk_score * 100)}%)`);
      load().catch(() => {});
    }
    if (event.event_type === "surplus.cleared") {
      setMessage(`Alert cleared: ${event.data.product_name} is no longer at risk`);
      load().catch(() => {});
    }
    if (["offer.claimed", "pickup.completed"].includes(event.event_type)) load().catch(() => {});
    if (event.event_type === "risk.updated") {          // forecast recalculated a product (M6)
      clearTimeout(reloadTimer.current);                  // several events in a row: reload once
      reloadTimer.current = setTimeout(() => load().catch(() => {}), 300);
    }
  });

  const startOffer = (alert) =>
    setDraft({
      product_id: alert.product_id, product_name: alert.name, category: categories[alert.product_id] || "other",
      quantity: Math.max(1, Math.round(alert.expected_surplus)), expiry_date: tomorrow(),
    });

  const publish = async (e) => {
    e.preventDefault();
    try {
      await api("/offers", { token, method: "POST",
        body: { ...draft, quantity: Number(draft.quantity), pickup_lat: pickup[0], pickup_lon: pickup[1] } });
      setMessage(`Offer published: ${draft.quantity} × ${draft.product_name}. Charities can see it now.`);
      setDraft(null);
      await load();
    } catch (err) {
      setMessage(err.message);
    }
  };

  return (
    <main className="layout">
      <section className="panel wide">
        <p className={connected ? "live on" : "live"}>{connected ? "● Live" : "○ Connecting…"}</p>
        {message && <p className="notice">{message}</p>}
        <h2>Surplus alerts</h2>
        {alerts.length === 0 && <p className="muted">No products at risk right now.</p>}
        <table className="table">
          <thead><tr><th>Product</th><th>Stock</th><th>Expected demand</th><th>Surplus</th><th>Risk</th><th /></tr></thead>
          <tbody>
            {alerts.map((a) => (
              <tr key={a.product_id} className={a.product_id === selected ? "selected" : ""}
                onClick={() => setSelected(a.product_id)}>
                <td>{a.name}</td><td>{a.stock}</td><td>{a.expected_demand}</td><td>{a.expected_surplus}</td>
                <td><span className="risk" style={{ "--risk": a.score }}>{Math.round(a.score * 100)}%</span></td>
                <td>{user.role === "manager" && <button onClick={() => startOffer(a)}>Offer to charities</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>

        {draft && (
          <form className="form card" onSubmit={publish}>
            <h3>Publish offer: {draft.product_name}</h3>
            <label>Quantity<input type="number" min="1" value={draft.quantity} onChange={(e) => setDraft({ ...draft, quantity: e.target.value })} /></label>
            <label>Expiry date<input type="date" value={draft.expiry_date} onChange={(e) => setDraft({ ...draft, expiry_date: e.target.value })} /></label>
            <label>Category
              <select value={draft.category} onChange={(e) => setDraft({ ...draft, category: e.target.value })}>
                {["bakery", "dairy", "produce", "prepared_meals", "meat_fish", "other"].map((c) => <option key={c}>{c}</option>)}
              </select>
            </label>
            <p className="muted">Click the map to set the pickup location.</p>
            <div className="minimap">
              <MapContainer center={pickup} zoom={12} style={{ height: "100%", width: "100%" }}>
                <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                <PickupPicker onPick={setPickup} />
                <CircleMarker center={pickup} radius={9} pathOptions={{ color: "#1a7f37" }} />
              </MapContainer>
            </div>
            <div className="row">
              <button>Publish</button>
              <button type="button" className="link" onClick={() => setDraft(null)}>Cancel</button>
            </div>
          </form>
        )}

        <h2>Sales and trends</h2>
        {trends.length === 0 && <p className="muted">Charts appear once products have sales.</p>}
        {trends.length > 0 && <Trends trends={trends} selected={selected} onSelect={setSelected} />}

        <h2>Your offers</h2>
        <ul className="list">
          {offers.map((o) => (
            <li key={o.id}><span><strong>{o.product_name}</strong> · {o.quantity} units · <span className="muted">{o.status.toLowerCase()}</span></span></li>
          ))}
        </ul>
      </section>
    </main>
  );
}

function trendText(t) {
  if (t.trend_pct == null) return "–";
  const arrow = t.trend_pct > 0 ? "▲" : t.trend_pct < 0 ? "▼" : "●";
  return `${arrow} ${t.trend_pct > 0 ? "+" : ""}${t.trend_pct}%`;
}

function Trends({ trends, selected, onSelect }) {
  const product = trends.find((t) => t.product_id === selected) || trends[0];
  const expected = product.forecast.reduce((sum, f) => sum + f.units, 0);
  return (
    <div className="trends">
      <div className="chips" role="tablist">
        {trends.map((t) => (
          <button key={t.product_id} role="tab" aria-selected={t.product_id === product.product_id}
            className={t.product_id === product.product_id ? "chip on" : "chip"} onClick={() => onSelect(t.product_id)}>
            {t.name}{t.alert && " ⚠"}
          </button>
        ))}
      </div>
      <div className="tiles">
        <div className="tile"><span>Sold, last 7 days</span><strong>{product.last_7_days}</strong>
          <em>{trendText(product)} vs the week before</em></div>
        <div className="tile"><span>In stock now</span><strong>{product.stock}</strong></div>
        <div className="tile"><span>Expected sales, next 3 days</span><strong>{Math.round(expected)}</strong>
          <em>{product.method.replace("_", "-")}</em></div>
      </div>
      <SalesChart history={product.history} forecast={product.forecast} name={product.name} />
      <table className="table compact">
        <thead><tr><th>Product</th><th>Sold, last 7 days</th><th>Week before</th><th>Trend</th></tr></thead>
        <tbody>
          {trends.map((t) => (
            <tr key={t.product_id} className={t.product_id === product.product_id ? "selected" : ""} onClick={() => onSelect(t.product_id)}>
              <td>{t.name}</td><td>{t.last_7_days}</td><td>{t.previous_7_days}</td><td>{trendText(t)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PickupPicker({ onPick }) {
  useMapEvents({ click: (e) => onPick([e.latlng.lat, e.latlng.lng]) });
  return null;
}
