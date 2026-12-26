import os
import json
from typing import List
from fastapi import FastAPI
from pydantic import BaseModel
import httpx

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

app = FastAPI(title="External AI Enrichment Adapter", version="1.0.0")

# definisce la struttura dei dati in input
class EnrichRequest(BaseModel):
    text: str # testo del messaggio da analizzare

# struttura dati in input per generare un riassunto dei commenti
class SummaryRequest(BaseModel):
    messages: List[str]
    stats: dict


def local_fallback_analysis(text: str) -> dict:
    lowercase_text = text.lower()
    toxic_words = {
        "idiot", "stupid", "moron", "dumbass",
        "asshole", "bastard", "bitch", "fuck",
        "shit", "fuck you", "motherfucker",
        "retard", "scumbag", "piece of shit",
        "kill yourself", "kill your self",
        "go die", "drop dead", "i will kill you",
        "you are worthless", "go to hell",
        "nobody likes you", "you deserve to die"
    }

    pos_words = {
        "good", "great", "excellent", "awesome",
        "amazing", "wonderful", "fantastic", "perfect",
        "beautiful", "brilliant", "outstanding",
        "love", "loved", "thanks", "helpful",
        "impressive", "satisfied", "recommended",
        "well done", "enjoyable", "incredible",
        "exceptional", "happy", "pleasant",
        "interesting", "useful", "appreciate",
        "superb", "delighted", "impressed"
    }

    neg_words = {
        "bad", "terrible", "awful", "horrible",
        "poor", "disappointing", "disappointed",
        "boring", "slow", "useless", "annoying",
        "frustrating", "unpleasant", "unacceptable",
        "worst", "unhappy", "dissatisfied",
        "hate", "dislike", "not good",
        "mediocre", "unreliable", "inefficient",
        "confusing", "frustrated", "overrated",
        "uncomfortable", "unprofessional", "regret",
        "disgusting", "pathetic", "frivolous",
        "shallow"
    }

    is_toxic = any(word in lowercase_text for word in toxic_words)
    if is_toxic:
        return {"label": "NEGATIVE", "score": 0.90, "toxicity": 0.85, "source": "local-fallback"}
    if any(word in lowercase_text for word in pos_words):
        return {"label": "POSITIVE", "score": 0.85, "toxicity": 0.02, "source": "local-fallback"}
    if any(word in lowercase_text for word in neg_words):
        return {"label": "NEGATIVE", "score": 0.80, "toxicity": 0.15, "source": "local-fallback"}
    return {"label": "NEUTRAL", "score": 0.75, "toxicity": 0.01, "source": "local-fallback"}


@app.get("/health")
def health():
    return {"status": "ok", "gemini_configured": bool(GEMINI_API_KEY)}


@app.post("/enrich")
async def enrich_text(payload: EnrichRequest):
    if not GEMINI_API_KEY:
        return local_fallback_analysis(payload.text)

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    prompt = (
        "Analyze the sentiment and toxicity of the following public guestbook message. "
        "Return ONLY a JSON object with keys: "
        "'label' (one of POSITIVE, NEUTRAL, NEGATIVE), "
        "'score' (float 0.0-1.0 confidence), "
        "'toxicity' (float 0.0-1.0 where >=0.7 means toxic/abusive). "
        f"Message: {payload.text}"
    )
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(url, json=body)
            response.raise_for_status()
            analysis_json = response.json()["candidates"][0]["content"]["parts"][0]["text"]
            analysis = json.loads(analysis_json)
            analysis["source"] = f"gemini:{GEMINI_MODEL}"
            return analysis
    except Exception:
        return local_fallback_analysis(payload.text)


@app.post("/summarize")
async def summarize_board(payload: SummaryRequest):
    if not payload.messages:
        return {"ai_summary": "Nessun messaggio approvato presente in bacheca."}

    if not GEMINI_API_KEY:
        return {
            "ai_summary": f"Riepilogo automatico: {len(payload.messages)} messaggi attivi. "
            f"Tasso di rifiuto attuale: {payload.stats.get('rejection_rate', 0)}%."
        }

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    prompt = (
        "Sei un assistente per moderatori di una bacheca pubblica. "
        "Riassumi in massimo 2 frasi in italiano il clima generale e i temi principali di questi messaggi: "
        f"{payload.messages[:15]}"
    )
    body = {"contents": [{"parts": [{"text": prompt}]}]}
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            response = await client.post(url, json=body)
            response.raise_for_status()
            summary = response.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            return {"ai_summary": summary}
    except Exception:
        return {
            "ai_summary": f"Riepilogo locale: {len(payload.messages)} messaggi approvati in bacheca."
        }
