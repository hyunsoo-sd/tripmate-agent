import json
import os
from collections import defaultdict
from datetime import date
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from google import genai

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")
GOOGLE_MAPS_BROWSER_KEY = os.getenv("GOOGLE_MAPS_BROWSER_KEY", "")

app = FastAPI(title="TripMate API", version="0.1.0")

allowed_origins = [
    "https://hyunsoo-sd.github.io",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class PlanRequest(BaseModel):
    destination: str = Field(min_length=1, max_length=80)
    start_date: date
    days: int = Field(ge=1, le=4)
    people: int = Field(ge=1, le=8)
    budget: int = Field(gt=0)
    interests: list[str] = Field(default_factory=list, max_length=8)
    extra_request: str = Field(default="", max_length=500)
    travel_mode: str = Field(default="DRIVE", pattern="^(DRIVE|WALK|TRANSIT|BICYCLE)$")


PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "days": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "day": {"type": "integer"},
                    "theme": {"type": "string"},
                    "stops": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "place_id": {"type": "string"},
                                "start_time": {"type": "string"},
                                "duration_minutes": {"type": "integer"},
                                "reason": {"type": "string"},
                            },
                            "required": ["place_id", "start_time", "duration_minutes", "reason"],
                        },
                    },
                },
                "required": ["day", "theme", "stops"],
            },
        },
    },
    "required": ["summary", "days"],
}


async def search_places(query: str, page_size: int = 8) -> list[dict[str, Any]]:
    if not GOOGLE_MAPS_API_KEY:
        raise HTTPException(status_code=503, detail="Google Maps API key is not configured.")
    url = "https://places.googleapis.com/v1/places:searchText"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.formattedAddress,"
            "places.location,places.types,places.googleMapsUri"
        ),
    }
    payload = {
        "textQuery": query,
        "pageSize": page_size,
        "languageCode": "ko",
    }
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.post(url, headers=headers, json=payload)
    if response.is_error:
        raise HTTPException(status_code=502, detail=f"Places API error: {response.text[:500]}")
    return response.json().get("places", [])


async def compute_route(origin: dict[str, Any], destination: dict[str, Any], mode: str) -> dict[str, Any]:
    url = "https://routes.googleapis.com/directions/v2:computeRoutes"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
        "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline",
    }
    payload = {
        "origin": {"location": {"latLng": {
            "latitude": origin["latitude"], "longitude": origin["longitude"]
        }}},
        "destination": {"location": {"latLng": {
            "latitude": destination["latitude"], "longitude": destination["longitude"]
        }}},
        "travelMode": mode,
        "languageCode": "ko",
        "units": "METRIC",
    }
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.post(url, headers=headers, json=payload)
    if response.is_error:
        return {"duration": None, "distance_meters": None, "polyline": None, "warning": response.text[:250]}
    routes = response.json().get("routes", [])
    if not routes:
        return {"duration": None, "distance_meters": None, "polyline": None}
    route = routes[0]
    return {
        "duration": route.get("duration"),
        "distance_meters": route.get("distanceMeters"),
        "polyline": route.get("polyline", {}).get("encodedPolyline"),
    }


@app.get("/api/config")
async def public_config():
    # This key is intended for browser use; restrict it to the GitHub Pages referrer in production.
    return {"google_maps_browser_key": GOOGLE_MAPS_BROWSER_KEY}


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "gemini_configured": bool(GEMINI_API_KEY),
        "maps_configured": bool(GOOGLE_MAPS_API_KEY),
    }


@app.post("/api/plan")
async def create_plan(request: PlanRequest):
    if not GEMINI_API_KEY:
        raise HTTPException(status_code=503, detail="Gemini API key is not configured.")
    if not GOOGLE_MAPS_API_KEY:
        raise HTTPException(status_code=503, detail="Google Maps API key is not configured.")

    # Keep the first MVP intentionally small to control latency and API usage.
    interests = request.interests or ["대표 관광지", "맛집"]
    queries = [f"{request.destination} {interest}" for interest in interests[:3]]
    raw_places: list[dict[str, Any]] = []
    for query in queries:
        raw_places.extend(await search_places(query, page_size=8))

    unique_places: dict[str, dict[str, Any]] = {}
    for place in raw_places:
        place_id = place.get("id")
        location = place.get("location")
        if place_id and location and place_id not in unique_places:
            unique_places[place_id] = {
                "place_id": place_id,
                "name": place.get("displayName", {}).get("text", "이름 미확인"),
                "address": place.get("formattedAddress", ""),
                "location": location,
                "types": place.get("types", []),
                "google_maps_url": place.get("googleMapsUri", ""),
            }

    candidates = list(unique_places.values())
    if len(candidates) < 2:
        raise HTTPException(status_code=502, detail="실제 장소 후보를 충분히 찾지 못했습니다. 여행지나 취향을 바꿔 다시 시도해 주세요.")

    prompt = f"""
당신은 한국어 여행 일정 설계 에이전트입니다.
아래 후보 장소만 사용해 {request.destination} {request.days}일 여행 일정을 만드세요.
장소 이름을 새로 지어내거나 후보에 없는 place_id를 사용하지 마세요.
하루 2~4개 장소를 배치하고, 이동 부담이 과도하지 않도록 지리적으로 가까운 장소를 묶으세요.
예산은 총 {request.budget:,}원, 인원은 {request.people}명입니다.
여행 시작일: {request.start_date.isoformat()}
여행 취향: {", ".join(interests)}
추가 요청: {request.extra_request or "없음"}
각 장소별 체류 시간은 45~150분 사이로 설정하세요.
장소별 비용은 임의로 단정하지 말고 reason에 비용 불확실성을 반영하세요.
summary와 days를 구성하고, 각 stop에는 place_id, start_time, duration_minutes, reason을 포함하세요.

후보 장소:
{json.dumps(candidates, ensure_ascii=False)}
"""
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        async with client.aio as async_client:
            response = await async_client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_json_schema": PLAN_SCHEMA,
                },
            )
        if not response.text:
            raise ValueError("Gemini returned an empty response.")
        plan = json.loads(response.text)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini API 처리 중 오류가 발생했습니다: {str(exc)[:300]}")

    candidate_by_id = {p["place_id"]: p for p in candidates}
    for day_plan in plan.get("days", []):
        safe_stops = []
        for stop in day_plan.get("stops", []):
            place = candidate_by_id.get(stop.get("place_id"))
            if place:
                safe_stops.append({**stop, "place": place})
        day_plan["stops"] = safe_stops

    route_summary = {"legs": [], "total_distance_meters": 0, "total_duration_seconds": 0}
    for day_plan in plan.get("days", []):
        stops = day_plan.get("stops", [])
        for index in range(len(stops) - 1):
            first = stops[index]["place"]["location"]
            second = stops[index + 1]["place"]["location"]
            leg = await compute_route(first, second, request.travel_mode)
            leg["from_place_id"] = stops[index]["place"]["place_id"]
            leg["to_place_id"] = stops[index + 1]["place"]["place_id"]
            leg["day"] = day_plan.get("day")
            route_summary["legs"].append(leg)
            if leg.get("distance_meters"):
                route_summary["total_distance_meters"] += leg["distance_meters"]
            if leg.get("duration"):
                seconds = int(leg["duration"].rstrip("s"))
                route_summary["total_duration_seconds"] += seconds

    return {
        "summary": plan.get("summary", ""),
        "days": plan.get("days", []),
        "routes": route_summary,
        "candidate_count": len(candidates),
        "model": GEMINI_MODEL,
        "disclaimer": "장소 검색과 경로는 Google Maps Platform 응답을 사용합니다. 영업 여부·현장 상황·실제 지출은 방문 전에 다시 확인해야 합니다.",
    }
