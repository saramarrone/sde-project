import os
import re
import time
from collections import defaultdict
from fastapi import FastAPI
from pydantic import BaseModel

RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "10"))
BLACKLIST = {
    # Spam and unwanted advertising
    "click here",
    "buy now",
    "limited time offer",
    "exclusive offer",
    "special promotion",
    "act now",
    "subscribe now",
    "visit my website",
    "check out my profile",
    "buy followers",
    "buy likes",
    "boost your followers",
    "check my bio",
    "check my profile",

    # Financial scams
    "free money",
    "win money",
    "easy money",
    "get rich quick",
    "guaranteed profit",
    "guaranteed returns",
    "double your money",
    "risk-free investment",
    "make money fast",
    "instant cash",
    "crypto scam",
    "crypto-scam",
    "bitcoin giveaway",
    "investment opportunity",
    "send money now",

    # Fake prizes and giveaways
    "claim your prize",
    "claim your reward",
    "you have won",
    "you are a winner",
    "lottery winner",
    "free gift card",
    "free iphone",
    "exclusive giveaway",
    "claim your winnings",

    # Phishing and identity theft
    "verify your account",
    "confirm your password",
    "send your password",
    "provide your credentials",
    "update your payment details",
    "send your credit card number",
    "share your verification code",
    "send your bank details",
    "confirm your identity now",
    "your account will be suspended",

    # Gambling and betting spam
    "free spins",
    "casino bonus",
    "online casino",
    "bet now",
    "guaranteed bets",
    "free betting credits",

    # Illegal and suspicious offers
    "buy fake documents",
    "stolen credit cards",
    "fake passport",
    "buy stolen accounts",
    "hire a hacker",
    "buy fake reviews",

    # Harassment and threats
    "kill yourself",
    "go die",
    "i will kill you",
    "i will hurt you",
    "nobody likes you",
    "you deserve to die",
    "you are worthless",
    "death threat"
}

# dizionario degli orari di invio per autore, con lista vuota per i nuovi autori.
submission_times_by_author = defaultdict(list)

app = FastAPI(title="Content Moderation Service", version="1.0.0")

# definisce la struttura dei dati della richiesta di moderazione (json)
class ModerationRequest(BaseModel):
    author: str # nome dell'autore del messaggio
    message_text: str # testo del messaggio
    is_authenticated: bool = False # indica se l'autore è autenticato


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
