import { useState } from "react";
import { api } from "../api.js";

const CATEGORIES = [
  ["bakery", "Bakery"], ["dairy", "Dairy"], ["produce", "Fruit & veg"],
  ["prepared_meals", "Prepared meals"], ["meat_fish", "Meat & fish"], ["other", "Other"],
];

// Where the charity is, how much it can take and what it accepts: what matching-service needs.
export default function CharityProfile({ token, profile, location, onSaved, onCancel }) {
  const [form, setForm] = useState({
    name: profile?.name || "",
    daily_capacity: profile?.daily_capacity || 50,
    categories: profile?.categories || ["bakery", "produce"],
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const toggle = (value) => setForm((f) => ({
    ...f,
    categories: f.categories.includes(value) ? f.categories.filter((c) => c !== value) : [...f.categories, value],
  }));

  const save = async (e) => {
    e.preventDefault();
    setError("");
    if (!location) return setError("Click the map to place your charity.");
    if (form.categories.length === 0) return setError("Choose at least one type of food.");
    setBusy(true);
    try {
      const saved = await api("/charities/me", {
        token, method: "PUT",
        body: { ...form, daily_capacity: Number(form.daily_capacity), lat: location[0], lon: location[1] },
      });
      onSaved(saved);
    } catch (err) {
      setError(err.status === 422 ? "Please place your charity inside Warsaw." : err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card form profile" onSubmit={save}>
      <h3>{profile ? "Edit your charity" : "Set up your charity"}</h3>
      <p className="muted">
        Offers are matched to nearby charities that accept the food and still have space today.
        {location ? " Location set — click the map to move it." : " Click the map to place your charity."}
      </p>
      <label>Charity name
        <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
      </label>
      <label>Food you can take per day (units)
        <input type="number" min="1" max="10000" value={form.daily_capacity}
          onChange={(e) => setForm({ ...form, daily_capacity: e.target.value })} required />
      </label>
      <span className="field-label">Food you accept</span>
      <div className="chips">
        {CATEGORIES.map(([value, label]) => (
          <button type="button" key={value} className={form.categories.includes(value) ? "chip on" : "chip"}
            onClick={() => toggle(value)}>{label}</button>
        ))}
      </div>
      {error && <p className="alert">{error}</p>}
      <div className="row">
        <button className="btn-primary" disabled={busy}>{busy ? "Saving…" : "Save"}</button>
        {onCancel && <button type="button" className="link" onClick={onCancel}>Cancel</button>}
      </div>
    </form>
  );
}
