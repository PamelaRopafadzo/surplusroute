import { useCallback, useEffect, useState } from "react";
import { MapContainer, Marker, TileLayer, useMapEvents, CircleMarker } from "react-leaflet";
import { api } from "../api.js";
import { useLiveEvents } from "../useLiveEvents.js";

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

  const load = useCallback(async () => {
    const [a, o, p] = await Promise.all([
      api("/alerts?top=10", { token }), api("/offers", { token }), api("/products", { token }),
    ]);
    setAlerts(a);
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
              <tr key={a.product_id}>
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

function PickupPicker({ onPick }) {
  useMapEvents({ click: (e) => onPick([e.latlng.lat, e.latlng.lng]) });
  return null;
}
