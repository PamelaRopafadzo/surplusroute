# auth-service

Registration, login and JWT tokens for SurplusRoute. Owns the `auth_db` database (tables `organisations`, `users`).

| Endpoint | Purpose |
|---|---|
| `POST /auth/register` | Create a user and their organisation (roles: manager, staff, charity_coordinator) |
| `POST /auth/login` | Check email and password, return a signed JWT (valid 60 minutes) |
| `GET /auth/me` | Return the current user from the `Authorization: Bearer <token>` header |
| `GET /health` | Health check |

Security decisions: passwords are stored only as bcrypt hashes; login gives the same error for an unknown email and a wrong password; admins cannot self-register; the token carries the user id, role and organisation so other services can check permissions without calling auth-service.

## Run the tests
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
pytest
```

## Run with Docker
From the repository root: `docker compose up -d --build auth-service`, then open http://localhost:8001/docs.
