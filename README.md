# Colour Match – Outfit & Colour Combination Recommender Chatbot

A two-page website with a chatbot. You describe one garment you own ("navy blue shirt"); the bot suggests matching
bottoms, shoes and accessories, shows the colour palette and explains the colour relationship. It remembers the
conversation, so you can say "brown shoes instead", "make it formal" or "what about winter?".

**Stack:** Python · FastAPI · Uvicorn · Pydantic · HTML/CSS/JavaScript. No database. No API key needed.

---

## 1. Install and run (Windows)

You need **Python 3.9 or newer** (check with `python --version`).

**Easiest:** double-click `run.bat`. It creates the environment, installs packages, starts the server and opens the browser.

**Manual (Command Prompt):**
```bat
cd colour-match
python -m venv venv
venv\Scripts\activate
pip install -r backend\requirements.txt
python -m uvicorn backend.main:app --reload
```
> In PowerShell, if `activate` is blocked, run `Set-ExecutionPolicy -Scope Process RemoteSigned` first, or use Command Prompt.

Then open:

| URL | What |
|---|---|
| http://127.0.0.1:8000/ | Home page |
| http://127.0.0.1:8000/chat | Chatbot page |
| http://127.0.0.1:8000/docs | Swagger API documentation |
| http://127.0.0.1:8000/api/health | Health check |

Stop the server with `Ctrl + C`. (Mac/Linux: use `source venv/bin/activate` instead of `venv\Scripts\activate`.)

### Run the tests
```bat
python -m pytest -v
```

### Optional: AI mode
The project already supported Claude in the original version, and this is kept. It is **off by default**.
```bat
pip install anthropic
set ANTHROPIC_API_KEY=your-key
python -m uvicorn backend.main:app --reload
```
If the AI call fails for any reason the app silently falls back to the offline engine (`"mode": "offline-fallback"`).

---

## 2. Project structure
```
colour-match/
├── backend/
│   ├── main.py                    FastAPI app: routes, error handlers, rate limiter, static files
│   ├── schemas.py                 Pydantic models (request validation + response shape)
│   ├── engine.py                  Colour recommendation engine (original tables + new logic)
│   ├── prompt.txt                 System prompt for the optional AI mode (unchanged)
│   ├── requirements.txt
│   └── services/chatbot_service.py   Sessions + chooses offline engine or AI
├── frontend/
│   ├── index.html                 Page 1 – Home
│   ├── chat.html                  Page 2 – Chatbot
│   └── static/ css/style.css · js/main.js · js/chat.js · img/logo.svg
├── tests/                         99 automated tests (pytest)
├── docs/VIVA_QA.md                Viva questions and answers
├── run.bat                        One-click start for Windows
└── README.md
```
**Request flow:** `chat.js` → `POST /api/chat` → `main.py` (validate with Pydantic) → `ChatbotService` → `engine.process()` → JSON → drawn in the page.

### What changed from the original Flask project
| Original | Now |
|---|---|
| Flask `app.py` | FastAPI `backend/main.py` + Uvicorn |
| Manual validation code | Pydantic models in `schemas.py` |
| Browser sent the whole chat history every time | **Server keeps a session per chat** (`session_id`) |
| One page `index.html` | Separate home page and chatbot page |
| Engine only handled one top + colour | Engine also handles bottoms, dresses, occasion/season memory, swaps, explanations |
| Engine data tables | **Kept unchanged** at the top of `engine.py` |
| Claude AI option, `prompt.txt`, rate limiter, status-only logging | **Kept** |

---

## 3. API documentation
Interactive version: `/docs`. All errors use the same shape: `{"success": false, "error": "readable message"}`.

### `GET /` and `GET /chat`
Return the home page and the chatbot page (HTML).

### `GET /api/health`
```json
{"status": "ok", "service": "Colour Match", "version": "1.0.0", "mode": "offline", "active_sessions": 0}
```

### `POST /api/chat`
Request:
```json
{ "message": "I have a navy blue shirt", "session_id": "session_123",
  "occasion": "formal", "season": "winter", "gender": "women" }
```
Only `message` is required. `session_id` defaults to `"default"`. The other three are optional (`""` clears one).

| Field | Rules |
|---|---|
| `message` | 1–300 characters, not blank |
| `session_id` | 1–64 characters: letters, digits, `_`, `-` |
| `occasion` | `casual`, `formal`, `party` |
| `season` | `summer`, `winter` |
| `gender` | `men`, `women` |

Response (a recommendation):
```json
{
  "success": true, "session_id": "session_123", "type": "recommendation", "mode": "offline",
  "response": "For your navy shirt, try khaki chinos or jeans. Navy is a deep neutral ...",
  "recommendations": {
    "bottoms": ["Khaki chinos or jeans", "Light grey chinos or jeans"],
    "shoes": ["Brown sneakers", "White sneakers"],
    "accessories": ["A silver watch", "A brown belt"],
    "relation": "Neutral contrast", "why": "Navy is a deep neutral ..."
  },
  "palette": [ {"label": "Your piece", "name": "navy", "hex": "#1F2A4F"}, "... 3 more ..." ],
  "context": {"item": "navy shirt", "colour": "navy", "occasion": null, "season": null, "gender": null},
  "suggestions": ["Make it formal", "What about winter?", "..."]
}
```
* `type` is `recommendation`, `question` (bot needs more information) or `info` (greeting, help, off-topic).
* The partner key depends on your piece: **`bottoms`** for a top, **`tops`** for jeans/skirts, **`layers`** for a dress.
* `recommendations` is left out of the JSON for `question` and `info` replies.

| Status | When |
|---|---|
| 200 | OK |
| 422 | Empty/blank/too-long message, bad JSON, invalid `session_id` or preference |
| 429 | More than 30 requests per minute from one address |
| 500 | Unexpected server error (clean message, no stack trace) |

### `POST /api/chat/reset`
`{"session_id": "session_123"}` → `{"success": true, "message": "Conversation cleared."}`. Used by the **New Chat** button.

---

## 4. How the chatbot understands messages
`engine.process()` checks the message in this order and stops at the first match:

1. **Start over** words → clear memory.
2. **Swap one part** ("what about beige pants instead?") → keep the outfit, change that part.
3. **New piece with colour** ("navy shirt", "black jeans", "red dress") → new outfit. Extra parts in the same message are used too ("navy shirt with brown shoes").
4. **Colour for shoes/accessories** ("brown shoes instead").
5. **Only a colour** ("what about red?") → same garment, new colour.
6. **Only a garment** ("I have a shirt") → bot asks for the colour, then uses your answer.
7. **Follow-ups without a colour** ("make it formal", "what about winter?", "show another option", "why does this work?").
8. **Greetings / thanks / help**, then a polite redirect for anything unrelated.

Occasion, season and style words are detected anywhere in a message and stay remembered for the session.

---

## 5. Testing results
Tested on Python 3.12 / FastAPI 0.165 / Pydantic 2.14 (Linux). Not run on a Windows machine.

| Test set | Result |
|---|---|
| `python -m pytest` – engine and API (in-memory) | **99 passed** |
| Real Uvicorn server + `curl` (pages, `/docs`, `/openapi.json`, health, chat, errors) | all returned expected status codes |
| Real Chromium browser (Playwright) – 29 checks on both pages | **29 / 29 passed** |

Covered: home page and sections · navigation Home → Chat → Home · server start-up · `/api/health` · `/docs` and `/openapi.json` ·
colour matching for all 17 colours × bottoms/tops/dresses × 3 occasions × 3 season settings (none, summer, winter) × 2 style settings ·
aliases (burgundy, navy blue, gray…) · follow-ups and swaps · session isolation · New Chat clears memory ·
empty/blank/too-long/malformed input · rate limit · 500 handling · off-topic questions (also mid-conversation) ·
works with **no API key** · AI-mode conversion and fallback (**using mocks – the live Claude API was not called**) ·
loading indicator · server-error and network-failure messages in the browser · HTML in a message is not executed · no horizontal scroll on a 390 px phone screen.

---

## 6. Scope
### Completed (40% prototype)
Home page (logo, navigation, hero, how it works, features, about, contact, footer) · chatbot page (welcome message, right/left bubbles,
Enter key, New Chat, suggested questions, palette visualisation, outfit cards, Home button) · FastAPI backend with the four required endpoints
(+ reset) · Pydantic validation and error handling · existing engine reused and extended · occasion and season · conversation context ·
offline mode · tests · Swagger docs.

### Remaining (60% – future development)
User accounts and login · database and saved outfits · user profiles / wardrobe · admin dashboard · analytics ·
photo upload and colour detection from images · machine-learning recommendations · more colours, garments and cultural styles ·
shopping links / payments · deployment, HTTPS and monitoring.

---

## 7. Notes
* **Memory:** sessions live in the server's memory and disappear on restart. That is intentional for the prototype (no database yet). The oldest of 500 sessions is dropped.
* **Contact section:** the "Email the team" button uses the placeholder `hello@colourmatch.example`. Change it in `frontend/index.html` before presenting.
* **Fonts:** the pages load Fraunces and Figtree from Google Fonts. Offline, they fall back to Georgia and the system font, and everything still works.
* **Viva preparation:** see `docs/VIVA_QA.md`.
* **CI/CD:** GitHub Actions runs tests, a security scan and a Docker build on every push.