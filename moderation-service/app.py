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
    "check out my bio",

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

# serve a controllare se il Moderation Service è attivo
@app.get("/health")
def health():
    return {"status": "ok"}

# Client -> Submission Orchestrator -> Moderation Service 
# (checks length, URLs, blacklist, rate limit)
@app.post("/moderate")
def moderate(payload: ModerationRequest):
    flags = [] # lista per segnare problemi trovati
    text = payload.message_text.strip()

    # Controlla la lunghezza del messaggio
    if len(text) <= 1 or len(text) > 1000:
        flags.append("INVALID_LENGTH") # se la lunghezza non rispetta il range aggiunge un FLAG

    # Controlla la presenza di URL nel messaggio
    if re.search(r"(https?://|www\.)", text, re.IGNORECASE):
        flags.append("SPAM_URL") # se trova un URL aggiunge un FLAG

    lowercase_text = text.lower() # converte il testo in minuscolo per controntarlo con la balcklist

    # Sostituisce i numeri utilizzati per mascherare parole vietate
    lowercase_text = lowercase_text.translate(str.maketrans({
        "1": "i",
        "3": "e",
        "4": "a",
        "5": "s",
        "6": "g",
        "8": "b",
        "0": "o"
    }))

    # Controlla se il messaggio contiene parole vietate
    if any(word in lowercase_text for word in BLACKLIST):
        flags.append("BLACKLIST_WORD")


    now = time.time()
    author_limit = RATE_LIMIT_PER_MIN * (2 if payload.is_authenticated else 1)
    
    recent_submission_times = [] # lista per salvare msg ultimi 60 secondi

    for submitted_at in submission_times_by_author[payload.author]:
        if now - submitted_at < 60: # se il msg è più recente di 60 secondi lo aggiunge alla lista
            recent_submission_times.append(submitted_at)

    # Controlla se n msg autore negli ultimi 60 secondi supera il limite consentito
    if len(recent_submission_times) >= author_limit:
        flags.append("RATE_LIMIT_EXCEEDED") # in caso aggiunge un flag
    # Aggiunge l'orario di adesso alla lista (così conta anche questo tentativo)
    recent_submission_times.append(now)
    # aggiorna la lista degli invii dell'autore eliminando messaggi più vecchi di 60s
    submission_times_by_author[payload.author] = recent_submission_times

    is_safe = len(flags) == 0 # se non ci sono flag è safe
    
    # ritorna il risultato dell'analisi
    return {
        "status": "APPROVED" if is_safe else "REJECTED",
        "is_safe": is_safe,
        "flags": flags,
    }
