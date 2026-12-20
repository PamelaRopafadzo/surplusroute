# frontend

React + Leaflet web app for SurplusRoute.

| Role | What they see |
|---|---|
| Store manager / staff | Surplus alerts (updated live), "Offer to charities" with a pickup location picked on the map, and their offers |
| Platform admin | Counts of organisations and users, tables of both, and a live feed of every offer, claim, alert and pickup on the network |
| Charity coordinator (M4) | Sets location, daily capacity and accepted food; sees only offers matched to it, with distance; sees its pickup route drawn on the map with arrival times |
| Charity coordinator (M3) | A map of Warsaw with available offers as pins that appear live, and a Claim button (a lost race shows "Another charity claimed this offer first") |

The browser talks to one address only: `/api/...` and `/ws` are routed to the services by the Traefik gateway (in Docker) or by Vite (in development), so no CORS setup is needed. nginx only serves the built app.

## Admin account
Admins cannot self-register. auth-service creates one on start-up from `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env` (which git ignores).

## Run with Docker
From the repository root: `docker compose up -d --build`, then open http://localhost:3000.

## Run in development
With the services running in Docker:
```bash
cd frontend
npm install
npm run dev
```
Then open http://localhost:3000.
