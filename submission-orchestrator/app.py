import os
import json
import asyncio
from typing import Optional
from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import httpx
import jwt
import redis

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
DATA_SERVICE_URL = os.getenv("DATA_SERVICE_URL", "http://localhost:8005")
MODERATION_SERVICE_URL = os.getenv("MODERATION_SERVICE_URL", "http://localhost:8003")
EXTERNAL_ADAPTER_URL = os.getenv("EXTERNAL_ADAPTER_URL", "http://localhost:8006")
JWT_SECRET = os.getenv("JWT_SECRET", "super-secret-sde-key-change-in-prod")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

broker = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)

app = FastAPI(title="Post Submission Orchestrator", version="1.0.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


class LoginRequest(BaseModel):
    username: str
    password: str = ""
    role: str = "user"


class SubmitRequest(BaseModel):
    author: Optional[str] = "Anonymous"
    message_text: str


def decode_token(authorization: Optional[str]) -> Optional[dict]:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split(" ", 1)[1]
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


@app.post("/api/v1/auth/login")
def login(payload: LoginRequest):
    if payload.role == "admin":
        if payload.password != ADMIN_PASSWORD:
            raise HTTPException(status_code=401, detail="Invalid admin credentials")
        claims = {"sub": payload.username or "admin", "role": "admin"}
    else:
        claims = {"sub": payload.username or "user", "role": "user"}
    token = jwt.encode(claims, JWT_SECRET, algorithm="HS256")
    return {"access_token": token, "token_type": "bearer", "role": claims["role"]}


@app.post("/api/v1/submit", status_code=201)
async def submit_message(
    payload: SubmitRequest, authorization: Optional[str] = Header(default=None)
):
    user_claims = decode_token(authorization)
    author = user_claims["sub"] if user_claims else (payload.author or "Anonymous")
    is_authenticated = user_claims is not None

    async with httpx.AsyncClient(timeout=8.0) as client:
        # L'analisi del testo e la moderazione possono partire insieme.
        enrichment_request = client.post(
            f"{EXTERNAL_ADAPTER_URL}/enrich", json={"text": payload.message_text}
        )
        moderation_request = client.post(
            f"{MODERATION_SERVICE_URL}/moderate",
            json={
                "author": author,
                "message_text": payload.message_text,
                "is_authenticated": is_authenticated,
            },
        )
        enrichment_response, moderation_response = await asyncio.gather(
            enrichment_request, moderation_request
        )
        enrichment = enrichment_response.json()
        moderation = moderation_response.json()

        flags = list(moderation.get("flags", []))
        toxicity = float(enrichment.get("toxicity", 0.0))
        if toxicity >= 0.7:
            flags.append("TOXIC_LANGUAGE")

        is_safe = len(flags) == 0

        if not is_safe:
            await client.post(f"{DATA_SERVICE_URL}/records/rejected")
            try:
                broker.publish(
                    "guestbook.events",
                    json.dumps({"event": "message.rejected", "flags": flags}),
                )
            except Exception:
                pass
            return JSONResponse(
                status_code=422,
                content={
                    "status": "REJECTED",
                    "moderation": {"status": "REJECTED", "is_safe": False, "flags": flags},
                },
            )

        save_response = await client.post(
            f"{DATA_SERVICE_URL}/records",
            json={
                "author": author,
                "message_text": payload.message_text,
                "sentiment": enrichment.get("label", "NEUTRAL"),
                "sentiment_score": enrichment.get("score", 0.5),
                "toxicity": toxicity,
            },
        )
        saved_record = save_response.json()
        try:
            broker.publish(
                "guestbook.events",
                json.dumps({"event": "message.submitted", "id": saved_record["id"]}),
            )
        except Exception:
            pass

        return {
            "status": "SUCCESS",
            "data": {
                **saved_record,
                "sentiment_analysis": {
                    "label": enrichment.get("label", "NEUTRAL"),
                    "score": enrichment.get("score", 0.5),
                    "toxicity": toxicity,
                },
                "moderation": {"status": "APPROVED", "is_safe": True, "flags": []},
            },
        }
