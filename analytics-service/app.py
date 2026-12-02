import os
import asyncio
import json
from typing import List
from fastapi import FastAPI
from pydantic import BaseModel
import httpx
import redis.asyncio as aioredis

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
EXTERNAL_ADAPTER_URL = os.getenv("EXTERNAL_ADAPTER_URL", "http://localhost:8006")

app = FastAPI(title="Analytics Engine Service", version="1.0.0")
recent_events_count = 0


class AnalyzeRequest(BaseModel):
    messages: List[dict]
    stats: dict
    include_ai_summary: bool = False


async def broker_listener():
    global recent_events_count
    while True:
        try:
            r = aioredis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
            pubsub = r.pubsub()
            await pubsub.subscribe("guestbook.events")
            async for msg in pubsub.listen():
                if msg["type"] == "message":
                    recent_events_count += 1
        except Exception:
            await asyncio.sleep(3)


@app.on_event("startup")
async def startup_event():
    asyncio.create_task(broker_listener())


@app.get("/health")
def health():
    return {"status": "ok", "broker_events_processed": recent_events_count}


@app.post("/analyze")
async def analyze(payload: AnalyzeRequest):
    received = payload.stats.get("total_received", 0)
    approved = payload.stats.get("total_approved", 0)
    rejected = payload.stats.get("total_rejected", 0)
    rejection_rate = round((rejected / received * 100), 2) if received > 0 else 0.0

    dist = {"POSITIVE": 0, "NEUTRAL": 0, "NEGATIVE": 0}
    for m in payload.messages:
        lbl = m.get("sentiment", "NEUTRAL").upper()
        if lbl in dist:
            dist[lbl] += 1
        else:
            dist["NEUTRAL"] += 1

    insights = {
        "total_received": received,
        "total_approved": approved,
        "total_rejected": rejected,
        "rejection_rate": rejection_rate,
        "sentiment_distribution": dist,
    }

    if payload.include_ai_summary:
        texts = [m.get("message_text", "") for m in payload.messages]
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.post(
                    f"{EXTERNAL_ADAPTER_URL}/summarize",
                    json={"messages": texts, "stats": insights},
                )
                if resp.status_code == 200:
                    insights["ai_summary"] = resp.json().get("ai_summary")
        except Exception:
            insights["ai_summary"] = "Riepilogo AI temporaneamente non disponibile."

    return insights
