import { useCallback, useEffect, useState } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import { api } from "../api.js";
import { useLiveEvents } from "../useLiveEvents.js";

const WARSAW = [52.2297, 21.0122];

// Charity view: available offers as live pins; claim with one click.
export default function CharityMap({ token, user }) {
  const [offers, setOffers] = useState({});
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    const list = await api("/offers", { token });
    // Collected offers are finished: keep the map to what can still be claimed or collected
    setOffers(Object.fromEntries(list.filter((o) => o.status !== "COMPLETED").map((o) => [o.id, o])));
  }, [token]);

  useEffect(() => {
    load().catch((e) => setMessage(e.message));
  }, [load]);

  const connected = useLiveEvents(token, (event) => {
    const d = event.data || {};
    if (event.event_type === "offer.created") {
      setOffers((current) => ({ ...current, [d.offer_id]: { ...offerFromEvent(d), isNew: true } }));
      setMessage(`New offer: ${d.quantity} × ${d.product_name}`);
    }
    if (event.event_type === "offer.claimed") {
      setOffers((current) => {
        const next = { ...current };
        if (d.claimed_by_org === user.organisationId) next[d.offer_id] = offerFromEvent(d);
        else delete next[d.offer_id];      // another charity was faster: remove the pin
        return next;
      });
    }
    if (event.event_type === "pickup.completed") {
      setOffers((current) => {
        const next = { ...current };
        delete next[d.offer_id];           // collected: no longer needs a pin
        return next;
      });
      setMessage(`Pickup completed: ${d.quantity} × ${d.product_name}`);
    }
  });

  const claim = async (offer) => {
    try {
      const updated = await api(`/offers/${offer.id}/claim`, { token, method: "POST", body: { version: offer.version } });
      setOffers((current) => ({ ...current, [updated.id]: updated }));
      setMessage(`Claimed ${updated.quantity} × ${updated.product_name}. Please collect before ${updated.expiry_date}.`);
    } catch (err) {
      if (err.status === 409) {
        setMessage("Another charity claimed this offer first.");
        await load();
      } else setMessage(err.message);
    }
  };

  const list = Object.values(offers);
  const mapped = list.filter((o) => o.pickup_lat != null && o.pickup_lon != null);

  return (
    <main className="layout">
      <section className="map">
        <MapContainer center={WARSAW} zoom={12} style={{ height: "100%", width: "100%" }}>
          <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
          {mapped.map((o) => (
            <CircleMarker key={o.id} center={[o.pickup_lat, o.pickup_lon]} radius={o.isNew ? 12 : 9}
              pathOptions={{ color: o.status === "AVAILABLE" ? "#16a34a" : "#555", fillOpacity: 0.7 }}>
              <Popup>
                <div className="popup">
                  <strong>{o.product_name}</strong>
                  <span>{o.quantity} units · expires {o.expiry_date}</span>
                  {o.status === "AVAILABLE"
                    ? <button className="btn-primary" onClick={() => claim(o)}>Claim</button>
                    : <em>Claimed by you</em>}
                </div>
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>
      </section>
      <aside className="panel">
        <p className={connected ? "live on" : "live"}>{connected ? "● Live" : "○ Connecting…"}</p>
        {message && <p className="notice">{message}</p>}
        <h2>Offers ({list.length})</h2>
        {list.length === 0 && <p className="muted">No offers right now. New ones appear here automatically.</p>}
        <ul className="list">
          {list.map((o) => (
            <li key={o.id}>
              <span><strong>{o.product_name}</strong> · {o.quantity} units</span>
              <span className="muted">expires {o.expiry_date} · {o.status.toLowerCase()}</span>
              {o.status === "AVAILABLE" && <button onClick={() => claim(o)}>Claim</button>}
            </li>
          ))}
        </ul>
      </aside>
    </main>
  );
}

function offerFromEvent(d) {
  return {
    id: d.offer_id, product_name: d.product_name, quantity: d.quantity, expiry_date: d.expiry_date,
    pickup_lat: d.pickup_lat, pickup_lon: d.pickup_lon, status: d.status, version: d.version,
  };
}
