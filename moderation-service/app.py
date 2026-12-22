import os
import re
import time
from collections import defaultdict
from fastapi import FastAPI
from pydantic import BaseModel

RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "10"))
BLACKLIST = {"casino", "viagra", "crypto-scam", "free-money"}
submission_times_by_author = defaultdict(list)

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

    lowercase_text = text.lower()
    if any(word in lowercase_text for word in BLACKLIST):
        flags.append("BLACKLIST_WORD")

    now = time.time()
    author_limit = RATE_LIMIT_PER_MIN * (2 if payload.is_authenticated else 1)
    recent_submission_times = [
        submitted_at
        for submitted_at in submission_times_by_author[payload.author]
        if now - submitted_at < 60
    ]
    if len(recent_submission_times) >= author_limit:
        flags.append("RATE_LIMIT_EXCEEDED")
    recent_submission_times.append(now)
    submission_times_by_author[payload.author] = recent_submission_times

    is_safe = len(flags) == 0
    return {
        "status": "APPROVED" if is_safe else "REJECTED",
        "is_safe": is_safe,
        "flags": flags,
    }
