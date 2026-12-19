# Service template

Starting point for every SurplusRoute microservice (FastAPI).

| File | Purpose |
|---|---|
| `app/main.py` | Creates the FastAPI app and the `/health` endpoint |
| `app/config.py` | Reads settings from environment variables |
| `tests/test_health.py` | Checks that `/health` responds |
| `Dockerfile` | Builds the service image with a health check |

## Run locally
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
pytest
uvicorn app.main:app --reload --port 8000
```
Then open http://localhost:8000/health and http://localhost:8000/docs.

## Create a new service
Copy this folder to `services/<name>-service/`, change `service_name` in `app/config.py`, and add routes.
