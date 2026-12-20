import { useCallback, useEffect, useState } from "react";
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, Tooltip, useMapEvents } from "react-leaflet";
import { api, ApiError } from "../api.js";
import { useLiveEvents } from "../useLiveEvents.js";
import CharityProfile from "./CharityProfile.jsx";

const WARSAW = [52.2297, 21.0122];

// Charity view: offers matched to this charity as live pins; claim with one click.
export default function CharityMap({ token, user }) {
  const [offers, setOffers] = useState({});
  const [message, setMessage] = useState("");
  const [profile, setProfile] = useState(undefined);       // undefined = loading, null = not set up yet
  const [editing, setEditing] = useState(false);
  const [location, setLocation] = useState(null);
  const [route, setRoute] = useState(null);

  const load = useCallback(async () => {
    const list = await api("/offers", { token });
    // Collected offers are finished: keep the map to what can still be claimed or collected
    setOffers(Object.fromEntries(list.filter((o) => o.status !== "COMPLETED").map((o) => [o.id, o])));
  }, [token]);

  useEffect(() => {
    load().catch((e) => setMessage(e.message));
    api("/routes/me", { token }).then(setRoute).catch(() => setRoute(null));   // 404 = nothing claimed yet
    api("/charities/me", { token })
      .then((p) => { setProfile(p); setLocation([p.lat, p.lon]); })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 404) setProfile(null);
        else { setProfile(null); setMessage("Matching is unavailable right now; you can still see and claim offers."); }
      });
  }, [load, token]);

  const remove = (id) => setOffers((current) => {
    const next = { ...current };
    delete next[id];
    return next;
  });

  const connected = useLiveEvents(token, (event) => {
    const d = event.data || {};
    if (event.event_type === "offer.matched") {
      const forMe = !d.charity_ids?.length || d.charity_ids.includes(user.organisationId);
      if (forMe) {
        const mine = d.plan?.find((p) => p.charity_id === user.organisationId);
        setOffers((current) => ({ ...current,
          [d.offer_id]: { ...offerFromEvent(d), km: mine?.km, planned_units: mine?.units, isNew: true } }));
        setMessage(`New offer for you: ${d.quantity} × ${d.product_name}${mine ? ` · ${mine.km.toFixed(1)} km away` : ""}`);
      } else {
        remove(d.offer_id);               // matching moved this offer to other charities
      }
    }
    if (event.event_type === "offer.claimed") {
      if (d.claimed_by_org === user.organisationId) setOffers((c) => ({ ...c, [d.offer_id]: offerFromEvent(d) }));
      else remove(d.offer_id);            // another charity was faster: remove the pin
    }
    if (event.event_type === "offer.cancelled") remove(d.offer_id);
    if (event.event_type === "route.planned") setRoute(d.stops?.length ? d : null);
    if (event.event_type === "pickup.completed") {
      remove(d.offer_id);                 // collected: no longer needs a pin
      setMessage(`Pickup completed: ${d.quantity} × ${d.product_name}`);
    }
  });

  const claim = async (offer) => {
    try {
      // claims this charity's planned share; if that is part of the offer, the rest stays for others (M5)
      const updated = await api(`/offers/${offer.id}/claim`, { token, method: "POST", body: { version: offer.version } });
      setOffers((current) => ({ ...current, [updated.id]: updated }));
      const part = updated.quantity < offer.quantity ? ` of ${offer.quantity}` : "";
      setMessage(`Claimed ${updated.quantity}${part} × ${updated.product_name}. Please collect before ${updated.expiry_date}.`);
      if (part) {
        // The offer was split: the rest stays on the map only if it is still there. A live
        // offer.matched event may already have moved it to other charities; reloading the
        // list here could put it back from an older answer (found while filming the demo, M6).
        const rest = offer.quantity - updated.quantity;
        setOffers((current) => (current[offer.id]
          ? { ...current, [offer.id]: { ...current[offer.id], quantity: rest, version: offer.version + 1 } }
          : current));
      }
    } catch (err) {
      if (err.status === 409) {
        setMessage("Another charity claimed this offer first.");
        await load();
      } else if (err.status === 403) {
        setMessage("This offer was matched to other charities.");
        await load();
      } else setMessage(err.message);
    }
  };

  // The charity confirms it has collected the food: stock goes down at the store (M6)
  const collect = async (offer) => {
    try {
      await api(`/offers/${offer.id}/complete`, { token, method: "POST" });
      remove(offer.id);
      setMessage(`Collected ${offer.quantity} × ${offer.product_name}. Thank you!`);
    } catch (err) {
      setMessage(err.message);
    }
  };

  const list = Object.values(offers);
  const mapped = list.filter((o) => o.pickup_lat != null && o.pickup_lon != null);
  const showForm = profile === null || editing;

  return (
    <main className="layout">
      <section className="map">
        <MapContainer center={location || WARSAW} zoom={12} style={{ height: "100%", width: "100%" }}>
          <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
          {showForm && <PickLocation onPick={setLocation} />}
          {location && (
            <CircleMarker center={location} radius={8} pathOptions={{ color: "#2563eb", fillOpacity: 0.9 }}>
              <Tooltip permanent direction="top" offset={[0, -8]}>{profile?.name || "Your charity"}</Tooltip>
            </CircleMarker>
          )}
          {route && <Polyline positions={route.path} pathOptions={{ color: "#2563eb", weight: 4, opacity: 0.7 }} />}
          {route?.stops.map((stop, i) => (
            <CircleMarker key={`stop-${stop.offer_id}`} center={[stop.lat, stop.lon]} radius={3}
              pathOptions={{ color: "#2563eb", fillOpacity: 1 }}>
              <Tooltip permanent direction="right" offset={[8, 0]} className="stop-label">{i + 1}</Tooltip>
            </CircleMarker>
          ))}
          {mapped.map((o) => (
            <CircleMarker key={o.id} center={[o.pickup_lat, o.pickup_lon]} radius={o.isNew ? 12 : 9}
              pathOptions={{ color: o.status === "AVAILABLE" ? "#16a34a" : "#555", fillOpacity: 0.7 }}>
              <Popup>
                <div className="popup">
                  <strong>{o.product_name}</strong>
                  <span>{o.quantity} units · expires {o.expiry_date}</span>
                  {o.status === "AVAILABLE"
                    ? <button className="btn-primary" onClick={() => claim(o)}>{claimLabel(o)}</button>
                    : <button onClick={() => collect(o)}>Mark as collected</button>}
                </div>
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>
      </section>
      <aside className="panel">
        <p className={connected ? "live on" : "live"}>{connected ? "● Live" : "○ Connecting…"}</p>
        {message && <p className="notice">{message}</p>}
        {showForm ? (
          <CharityProfile token={token} profile={profile} location={location}
            onSaved={(p) => { setProfile(p); setEditing(false); setMessage("Saved. New offers will be matched to you."); }}
            onCancel={profile ? () => { setEditing(false); setLocation([profile.lat, profile.lon]); } : null} />
        ) : profile && (
          <div className="profile-summary">
            <span><strong>{profile.name}</strong> · {profile.daily_capacity} units/day</span>
            <button className="link" onClick={() => setEditing(true)}>Edit</button>
          </div>
        )}
        {route && (
          <div className="route card">
            <h3>Your pickup route</h3>
            <p className="muted">
              {Math.round(route.total_minutes)} min driving · {route.stops.length} stop{route.stops.length > 1 ? "s" : ""}
              {route.travel_times !== "road network" && " · estimated from straight-line distance"}
            </p>
            <ol>
              {route.stops.map((stop) => (
                <li key={stop.offer_id} className={stop.late ? "late" : ""}>
                  <strong>{stop.product_name}</strong> · {stop.quantity} units
                  <span className="muted"> · arrive after {Math.round(stop.arrive_minute)} min{stop.late && " · too late!"}</span>
                </li>
              ))}
            </ol>
            {!route.feasible && <p className="alert">Not every pickup can be reached before the food expires.</p>}
          </div>
        )}
        <h2>Offers for you ({list.length})</h2>
        {list.length === 0 && <p className="muted">No offers right now. New ones appear here automatically.</p>}
        <ul className="list">
          {list.map((o) => (
            <li key={o.id}>
              <span><strong>{o.product_name}</strong> · {o.quantity} units{o.km != null && ` · ${o.km.toFixed(1)} km`}</span>
              <span className="muted">expires {o.expiry_date} · {o.status.toLowerCase()}</span>
              {o.status === "AVAILABLE" && <button onClick={() => claim(o)}>{claimLabel(o)}</button>}
              {o.status === "CLAIMED" && <button onClick={() => collect(o)}>Mark as collected</button>}
            </li>
          ))}
        </ul>
      </aside>
    </main>
  );
}

function PickLocation({ onPick }) {
  useMapEvents({ click: (e) => onPick([e.latlng.lat, e.latlng.lng]) });
  return null;
}

function offerFromEvent(d) {
  return {
    id: d.offer_id, product_name: d.product_name, quantity: d.quantity, expiry_date: d.expiry_date,
    pickup_lat: d.pickup_lat, pickup_lon: d.pickup_lon, status: d.status, version: d.version,
  };
}

// "Claim 12 of 20" when matching planned only part of the offer for this charity (its free capacity)
function claimLabel(o) {
  return o.planned_units > 0 && o.planned_units < o.quantity ? `Claim ${o.planned_units} of ${o.quantity}` : "Claim";
}
