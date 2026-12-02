import os
import re
import time
from collections import defaultdict
from fastapi import FastAPI
from pydantic import BaseModel

RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "10"))
BLACKLIST = {"casino", "viagra", "crypto-scam", "free-money"}
author_hits = defaultdict(list)

app = FastAPI(title="Content Moderation Service", version="1.0.0")


class ModerationRequest(BaseModel):
    author: str
    message_text: str
    is_authenticated: bool = False


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/moderate")
def moderate(payload: ModerationRequest):
    flags = []
    text = payload.message_text.strip()

    if len(text) < 3 or len(text) > 500:
        flags.append("INVALID_LENGTH")

    if re.search(r"(https?://|www\.)", text, re.IGNORECASE):
        flags.append("SPAM_URL")

    lowered = text.lower()
    if any(word in lowered for word in BLACKLIST):
        flags.append("BLACKLIST_WORD")

    now = time.time()
    limit = RATE_LIMIT_PER_MIN * (2 if payload.is_authenticated else 1)
    recent = [t for t in author_hits[payload.author] if now - t < 60]
    if len(recent) >= limit:
        flags.append("RATE_LIMIT_EXCEEDED")
    recent.append(now)
    author_hits[payload.author] = recent

    is_safe = len(flags) == 0
    return {
        "status": "APPROVED" if is_safe else "REJECTED",
        "is_safe": is_safe,
        "flags": flags,
    }
