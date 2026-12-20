import { useState } from "react";
import { decodeToken, loadToken, saveToken } from "./api.js";
import Login from "./components/Login.jsx";
import CharityMap from "./components/CharityMap.jsx";
import StoreDashboard from "./components/StoreDashboard.jsx";
import AdminDashboard from "./components/AdminDashboard.jsx";

export default function App() {
  const [token, setToken] = useState(() => {
    const saved = loadToken();
    return saved && decodeToken(saved) ? saved : null;
  });
  const user = token ? decodeToken(token) : null;

  const signIn = (newToken) => {
    saveToken(newToken);
    setToken(newToken);
  };
  const signOut = () => {
    saveToken(null);
    setToken(null);
  };

  if (!user) return <Login onSignedIn={signIn} />;

  return (
    <div className="app">
      <header className="topbar">
        <span className="brand">🌱 SURPLUSROUTE</span>
        <div className="who">
          <span className="role">{user.role.replace("_", " ")}</span>
          <button className="btn-secondary" onClick={signOut}>Sign out</button>
        </div>
      </header>
      {user.role === "admin" && <AdminDashboard token={token} />}
      {user.role === "charity_coordinator" && <CharityMap token={token} user={user} />}
      {(user.role === "manager" || user.role === "staff") && <StoreDashboard token={token} user={user} />}
    </div>
  );
}
