import os
import json
import uuid
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import redis

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)

app = FastAPI(title="Guestbook Data Service", version="1.0.0")


class ApprovedRecordIn(BaseModel):
    author: str
    message_text: str
    sentiment: str = "NEUTRAL"
    sentiment_score: float = 0.5
    toxicity: float = 0.0


@app.get("/health")
def health():
    return {"status": "ok", "redis": r.ping()}


@app.post("/records", status_code=201)
def create_approved_record(payload: ApprovedRecordIn):
    msg_id = f"msg_{uuid.uuid4().hex[:8]}"
    record = {
        "id": msg_id,
        "author": payload.author,
        "message_text": payload.message_text,
        "sentiment": payload.sentiment,
        "sentiment_score": payload.sentiment_score,
        "toxicity": payload.toxicity,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    pipe = r.pipeline()
    pipe.lpush("guestbook:approved_ids", msg_id)
    pipe.set(f"guestbook:msg:{msg_id}", json.dumps(record))
    pipe.incr("stats:received")
    pipe.incr("stats:approved")
    pipe.execute()
    return record


@app.post("/records/rejected", status_code=200)
def register_rejected():
    pipe = r.pipeline()
    pipe.incr("stats:received")
    pipe.incr("stats:rejected")
    res = pipe.execute()
    return {"total_received": res[0], "total_rejected": res[1]}


@app.get("/records")
def list_records():
    ids = r.lrange("guestbook:approved_ids", 0, -1)
    messages = []
    for mid in ids:
        raw = r.get(f"guestbook:msg:{mid}")
        if raw:
            messages.append(json.loads(raw))
    stats = {
        "total_received": int(r.get("stats:received") or 0),
        "total_approved": int(r.get("stats:approved") or 0),
        "total_rejected": int(r.get("stats:rejected") or 0),
    }
    return {"messages": messages, "stats": stats}


@app.delete("/records/{msg_id}")
def delete_record(msg_id: str):
    key = f"guestbook:msg:{msg_id}"
    if not r.exists(key):
        raise HTTPException(status_code=404, detail="Message not found")
    pipe = r.pipeline()
    pipe.delete(key)
    pipe.lrem("guestbook:approved_ids", 0, msg_id)
    pipe.execute()
    return {"deleted": msg_id}
