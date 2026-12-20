# TripMate API (MVP)

## Local setup

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Copy the repository root `.env.example` to `.env` and fill in `GEMINI_API_KEY`, `GOOGLE_MAPS_API_KEY`, and `GOOGLE_MAPS_BROWSER_KEY`. For a Maps Demo Key prototype, the same demo key can be used for both Maps variables. For a standard production project, create separate browser and server keys with appropriate restrictions. Never commit `.env`.

Run from the repository root:

```bash
uvicorn backend.main:app --reload
```

Health check: `http://127.0.0.1:8000/health`

API docs: `http://127.0.0.1:8000/docs`

## Endpoint

`POST /api/plan` accepts destination, start_date, days, people, budget, interests, extra_request, and travel_mode. It searches real candidate places with Places API (New), asks Gemini to arrange only those candidates, then calculates consecutive routes with Routes API.

## Notes

- Keep all API secrets on the server.
- Use separate, restricted keys for browser Maps JavaScript and server-side Places/Routes in a production deployment.
- The first MVP uses a small number of Places Text Search requests and route calls. Set quotas and monitor usage.
