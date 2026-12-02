# Smart Guestbook & Threat-Aware Message Board (SDE 2026/2027)

Architettura a microservizi a 4 layer logici (+ Message Broker e Web UI) per la moderazione preventiva, analisi semantica e analytics live di una bacheca pubblica.

## Architettura e Porte
- `frontend-ui` (`:8000`) — Interfaccia web pubblica e pannello moderatore (Admin).
- `submission-orchestrator` (`:8001`) — Process-Centric Service per l'invio messaggi (`POST /api/v1/submit`) + autenticazione JWT leggera (`POST /api/v1/auth/login`).
- `feed-orchestrator` (`:8002`) — Process-Centric Service per la consultazione bacheca (`GET /api/v1/board`) ed eliminazione admin (`DELETE /api/v1/messages/{id}`).
- `moderation-service` (`:8003`) — Business Logic per regole euristiche locali e decisione binaria (`APPROVED` / `REJECTED`).
- `analytics-service` (`:8004`) — Business Logic stateless per il calcolo dei 5 KPI + sottoscrizione eventi Redis Pub/Sub + executive summary AI.
- `data-service` (`:8005`) — Data Layer che incapsula l'accesso esclusivo a Redis.
- `external-adapter` (`:8006`) — Adapter Layer per Google Gemini API (`gemini-3.5-flash-lite`) con fallback locale.
- `redis` (`:6379`) — Storage in-memory + Message Broker (Pub/Sub).

## Avvio Rapido
1. Copia il file delle variabili d'ambiente:
   ```bash
   cp .env.example .env
   ```
   *(Opzionale: inserisci la tua `GEMINI_API_KEY` gratuita; senza chiave viene usato automaticamente il fallback euristico locale).*
2. Avvia l'intero stack con Docker Compose:
   ```bash
   docker compose up --build
   ```
3. Accedi ai servizi:
   - **Web UI:** http://localhost:8000
   - **Swagger UI Orchestratori:** http://localhost:8001/docs e http://localhost:8002/docs
   - **Test End-to-End:** `./test_e2e.sh`
