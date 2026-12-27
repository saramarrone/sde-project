# DATA SERVICE: gestisce la persistenza in Redis
# Salvare i messaggi approvati,
# Recuperare i messaggi salvati,
# Registrare quanti messaggi vengono rifiutati,
# Mantenere le statistiche dei messaggi ricevuti.
# NON DECIDE se un messaggio è APPROVATO o RIFIUTATO (<- Submission Orchestrator)

import os
import json
import uuid
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import redis

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

# oggetto per inviare COMANDI al database (REDIS)
redis_client = redis.Redis(
    host=REDIS_HOST, 
    port=REDIS_PORT, 
    decode_responses=True # converte risposte in bytes in stringhe
)


app = FastAPI(
    title="Guestbook Data Service", 
    version="1.0.0"
)


class ApprovedRecordIn(BaseModel):
    author: str
    message_text: str
    # Generati da: External Adapter
    # Inviati da: Submission Orchestrator
    # External Adapter -> Submission Orchestrator -> Data Service
    sentiment: str = "NEUTRAL"
    sentiment_score: float = 0.5
    toxicity: float = 0.0

# verifica che REDIS sia attivo
@app.get("/health")
def health():
    return {
        "status": "ok", 
        "redis": redis_client.ping() #facciamo il ping per controllare che il servizio esterno sia funzionante
        }

# Client -> Submission Orchestrator -> Data Service (adds ID and timestamp) -> Redis
@app.post("/records", status_code=201)
# utilizziamo struttura ApprovedRecordIn + ID e timestamp generati qui (non li aspettiamo dal client)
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
    # salva il messaggio in REDIS e aggiorna statistiche
    pipeline = redis_client.pipeline() # per eseguire tutti i comandi insieme
    pipeline.lpush("guestbook:approved_ids", msg_id)
    pipeline.set(f"guestbook:msg:{msg_id}", json.dumps(record)) # json.dumps converte dizionario in una stringa json
    pipeline.incr("stats:received")
    pipeline.incr("stats:approved")
    pipeline.execute()
    return record

# Client -> Submission Orchestrator -> Data Service (increments received and rejected counters) -> Redis
@app.post("/records/rejected", status_code=200)
def register_rejected():
    pipeline = redis_client.pipeline() # pipeline per inviare comandi a REDIS tutti insieme
    pipeline.incr("stats:received") # incrementa il contatore dei messaggi ricevuti
    pipeline.incr("stats:rejected") # incrementa il contatore dei messaggi rifiutati
    total_received, total_rejected = pipeline.execute() # esegue i comandi e restituisce i risultati
    return {"total_received": total_received, "total_rejected": total_rejected} #NON HO CAPITO PERCHE GLIELO PASSI COSI

# Client -> Feed Orchestrator -> Data Service (retrieves approved messages and stats) -> Redis
@app.get("/records")
def list_records():
    # recupera tutti i messaggi approvati da Redis (da 0 a -1 -> tutti i messaggi)
    message_ids = redis_client.lrange("guestbook:approved_ids", 0, -1)
    messages = [] # lista vuota in cui mettere i messaggi
    for message_id in message_ids: # itera su ogni messaggio approvato
        record_json = redis_client.get(f"guestbook:msg:{message_id}") # recupera il messaggio tramite ID
        if record_json: # se il messaggio esiste
            messages.append(json.loads(record_json)) # aggiunge il messaggio alla lista
    # recupera le statistiche da Redis, la chiave=total.. valore=int(redis_client.get("stats:...") or 0) -> se non esiste la chiave, restituisce 0
    stats = {
        "total_received": int(redis_client.get("stats:received") or 0),
        "total_approved": int(redis_client.get("stats:approved") or 0), 
        "total_rejected": int(redis_client.get("stats:rejected") or 0), 
    }
    # restituisce la lista di messaggi approvati e le statistiche
    return {"messages": messages, "stats": stats}

# Client -> Feed Orchestrator -> Data Service (deletes message by ID) -> Redis
@app.delete("/records/{msg_id}")
def delete_record(msg_id: str):
    key = f"guestbook:msg:{msg_id}" # crea la chiave del messaggio ("msg_a1b2c3d4" -> "guestbook:msg:msg_a1b2c3d4")
    if not redis_client.exists(key):
        raise HTTPException(status_code=404, detail="Message not found")
    pipeline = redis_client.pipeline()
    pipeline.delete(key) # elimina il messaggio da Redis
    pipeline.lrem("guestbook:approved_ids", 0, msg_id) # elimina l'ID del messaggio dalla lista dei messaggi approvati
    pipeline.execute()
    return {"deleted": msg_id} # restituisce l'ID del messaggio eliminato
