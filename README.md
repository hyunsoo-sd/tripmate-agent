# TripMate — AI 기반 국내·해외 통합 여행 계획 에이전트

TripMate는 사용자의 여행 조건을 이해하고 실제 장소 후보와 이동 경로를 바탕으로 일정을 구성하는 AI 여행 계획 에이전트 MVP입니다.

## Repository structure

- `index.html`: GitHub Pages 프론트엔드 (기존 정적 데모)
- `backend/main.py`: FastAPI 백엔드
- `backend/requirements.txt`: Python 의존성
- `.env.example`: 로컬 환경변수 템플릿 (실제 비밀키는 저장하지 않음)

## MVP architecture

1. Browser UI sends the user's trip request to FastAPI.
2. FastAPI searches real candidates using Google Places API (New).
3. Gemini 3.8 Flash selects and arranges only the returned place candidates.
4. FastAPI calculates consecutive legs using Google Routes API.
5. The API returns itinerary, place coordinates, and route polylines to the browser.

## Frontend

The existing GitHub Pages site remains available at:

https://hyunsoo-sd.github.io/tripmate-agent/

The current page is still the original demo UI. The next implementation step is connecting its form and results view to the new backend API and rendering a live Google map.

## Backend local setup

From the repository root:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
```

Copy `.env.example` to `.env` and set:

- `GEMINI_API_KEY`
- `GOOGLE_MAPS_API_KEY` (server-side Places/Routes requests)
- `GOOGLE_MAPS_BROWSER_KEY` (Maps JavaScript API; safe to expose only as a browser key with referrer restrictions)
- `GEMINI_MODEL=gemini-3.8-flash` (optional override)

Never commit `.env` or paste API keys into public source code.

Run from the repository root:

```bash
uvicorn backend.main:app --reload
```

- Health: http://127.0.0.1:8000/health
- Interactive API docs: http://127.0.0.1:8000/docs

## Deploy backend

For a Render Web Service, connect this repository and configure:

- Root Directory: `backend`
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn main:app --host 0.0.0.0 --port $PORT`

Add `GEMINI_API_KEY`, `GOOGLE_MAPS_API_KEY`, and optionally `GEMINI_MODEL` under the service's Environment settings.

## Current scope and limitations

The backend scaffold now contains the first API workflow, but it is not yet deployed or connected to the frontend. Real API results will only be available after credentials are configured and the backend is running. The current frontend still uses sample data. Real-time opening hours, bookings, live weather, exchange rates, and guaranteed prices are not part of this MVP.


## Deploy backend to Render

The repository includes `render.yaml` for a Render Blueprint deployment.

1. In Render, create a new **Blueprint** and select this GitHub repository.
2. Render reads `render.yaml` and creates the `tripmate-api` web service.
3. Enter the secret values for `GEMINI_API_KEY`, `GOOGLE_MAPS_API_KEY`, and `GOOGLE_MAPS_BROWSER_KEY` in the service environment.
4. After deployment, open `https://YOUR-RENDER-SERVICE.onrender.com/health` and confirm the service responds.
5. Replace the `API_BASE_URL` placeholder near the top of the script in `index.html` with the deployed Render service URL, then commit the change.

Never commit API keys to this repository. The browser key is visible to website visitors by design, so restrict it by HTTP referrer to the GitHub Pages domain and restrict it to the Maps JavaScript API. Keep the server key restricted to Places API and Routes API.
