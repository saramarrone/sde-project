import os
import asyncio
from typing import List
from fastapi import FastAPI
from pydantic import BaseModel
import httpx
import redis.asyncio as aioredis

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
EXTERNAL_ADAPTER_URL = os.getenv("EXTERNAL_ADAPTER_URL", "http://localhost:8006")

# riceve total_approved, total_rejected e total_received già pronti dentro payload.stats 
# (da feed-orchestrator, che li legge da data-service), li copia dentro insights e calcola sopra di essi le metriche derivate
#  — rejection_rate e sentiment_distribution — prima di passarli eventualmente a external-adapter per
#  l'ai_summary.
app = FastAPI(title="Analytics Engine Service", version="1.0.0")
broker_events_processed = 0 # contatore di quanti eventi/notifiche analytics-service ha ricevuto da Redis

# Modello dei dati che l'Analytics Service si aspetta in ingresso 
class AnalyzeRequest(BaseModel):
    messages: List[dict] # lista completa dei messaggi approvati (dict - un dizionario per ogni msg [id, author, message_text, ...])
    stats: dict # stats total_received, total_approved e total_rejected [calcolate da DATA SERVICE]
    include_ai_summary: bool = False # se true, viene chiesto a external-adapter di calcolare l'ai_summary


# Funzione asincrona che gira in background e ascolta gli eventi pubblicati su Redis
async def broker_listener():
    global broker_events_processed
    while True:
        # Prova a connettersi a Redis e ad ascoltare i messaggi
        try:
            # crea connessione asincrona a Redis
            redis_client = aioredis.Redis(
                host=REDIS_HOST, port=REDIS_PORT, decode_responses=True # decode_responses=True significa che i messaggi verranno decodificati automaticamente da bytes a stringhe
            )
            pubsub = redis_client.pubsub() # Attiva la modalità di ascolto in tempo reale (Pub/Sub) su Redis
            await pubsub.subscribe("guestbook.events") # Si iscrive al canale "guestbook.events" per ricevere le notifiche
            # Resta in attesa e legge ogni evento che arriva su quel canale
            async for event in pubsub.listen():
                if event["type"] == "message":
                    broker_events_processed += 1
        except Exception:
            await asyncio.sleep(3)

# Quando l'app si avvia, crea un task che esegue la funzione broker_listener in background
@app.on_event("startup")
async def startup_event():
    asyncio.create_task(broker_listener())


@app.get("/health")
def health():
    return {"status": "ok", "broker_events_processed": broker_events_processed}


# Client -> Feed Orchestrator -> Analytics Service (computes stats & sentiment) [-> External Adapter]
# Calcola statistiche (tasso di rifiuto e sentiment) e, se richiesto, aggiunge il riassunto AI.
@app.post("/analyze")
async def analyze(payload: AnalyzeRequest):
    total_received = payload.stats.get("total_received", 0)
    total_approved = payload.stats.get("total_approved", 0)
    total_rejected = payload.stats.get("total_rejected", 0)
    rejection_rate = (
        round(total_rejected / total_received * 100, 2) if total_received > 0 else 0.0
    )

    sentiment_distribution = {"POSITIVE": 0, "NEUTRAL": 0, "NEGATIVE": 0}
    for message in payload.messages:
        sentiment = message.get("sentiment", "NEUTRAL").upper()
        if sentiment in sentiment_distribution:
            sentiment_distribution[sentiment] += 1
        else:
            sentiment_distribution["NEUTRAL"] += 1

    insights = {
        "total_received": total_received,
        "total_approved": total_approved,
        "total_rejected": total_rejected,
        "rejection_rate": rejection_rate,
        "sentiment_distribution": sentiment_distribution,
    }

    if payload.include_ai_summary:
        message_texts = [message.get("message_text", "") for message in payload.messages]
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                response = await client.post(
                    f"{EXTERNAL_ADAPTER_URL}/summarize",
                    json={"messages": message_texts, "stats": insights},
                )
                if response.status_code == 200:
                    insights["ai_summary"] = response.json().get("ai_summary")
        except Exception:
            insights["ai_summary"] = "Riepilogo AI temporaneamente non disponibile."

    return insights
