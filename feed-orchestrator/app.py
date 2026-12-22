import os
from typing import Optional
from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
import httpx
import jwt

DATA_SERVICE_URL = os.getenv("DATA_SERVICE_URL", "http://localhost:8005")
ANALYTICS_SERVICE_URL = os.getenv("ANALYTICS_SERVICE_URL", "http://localhost:8004")
JWT_SECRET = os.getenv("JWT_SECRET", "super-secret-sde-key-change-in-prod")

app = FastAPI(title="Board Feed Orchestrator", version="1.0.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


def get_role(authorization: Optional[str]) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        return "anonymous"
    token = authorization.split(" ", 1)[1]
    try:
        claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        return claims.get("role", "user")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")


@app.get("/api/v1/board")
async def get_board(authorization: Optional[str] = Header(default=None)):
    role = get_role(authorization)
    is_admin = role == "admin"

    async with httpx.AsyncClient(timeout=8.0) as client:
        records_response = await client.get(f"{DATA_SERVICE_URL}/records")
        records = records_response.json()
        messages = records.get("messages", [])
        stats = records.get("stats", {})

        analytics_response = await client.post(
            f"{ANALYTICS_SERVICE_URL}/analyze",
            json={
                "messages": messages,
                "stats": stats,
                "include_ai_summary": is_admin,
            },
        )
        insights = analytics_response.json()

        if not is_admin:
            insights.pop("total_rejected", None)
            insights.pop("rejection_rate", None)

        public_messages = [
            {
                "id": message["id"],
                "author": message["author"],
                "message_text": message["message_text"],
                "sentiment": message["sentiment"],
                "created_at": message["created_at"],
            }
            for message in messages
        ]

        return {"status": "SUCCESS", "role": role, "messages": public_messages, "insights": insights}


@app.delete("/api/v1/messages/{msg_id}")
async def delete_message(msg_id: str, authorization: Optional[str] = Header(default=None)):
    if get_role(authorization) != "admin":
        raise HTTPException(status_code=403, detail="Admin privileges required")
    async with httpx.AsyncClient(timeout=5.0) as client:
        response = await client.delete(f"{DATA_SERVICE_URL}/records/{msg_id}")
        if response.status_code == 404:
            raise HTTPException(status_code=404, detail="Message not found")
        return {"status": "DELETED", "id": msg_id}
