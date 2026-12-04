# Viva questions and answers – Colour Match

**1. What does your project do?**
It is a chatbot website. The user names a garment and its colour; the bot suggests matching bottoms, shoes and accessories, shows a colour palette and explains the colour relationship.

**2. Why FastAPI and not Flask?**
FastAPI validates requests automatically with Pydantic, gives interactive documentation at `/docs` for free, uses type hints that make the code easier to read, and runs on Uvicorn, a fast ASGI server. The assignment also required it.

**3. Explain the architecture.**
Three layers. *Presentation:* `index.html`, `chat.html`, `chat.js`. *Application:* `main.py` (routes) and `chatbot_service.py` (sessions). *Logic:* `engine.py` (colour rules). The browser only talks to `/api/chat`; the engine knows nothing about the web.

**4. What is Pydantic and where do you use it?**
A library that checks data against a model. In `schemas.py`, `ChatRequest` rejects blank or over-300-character messages and invalid session IDs before my code runs. `ChatResponse` guarantees the shape of the JSON I return.

**5. How does the chatbot remember the conversation?**
The browser creates a `session_id` for each chat. The server keeps a `Context` object per session in memory (garment, colour, occasion, season, swaps). A follow-up like "make it formal" updates that context instead of starting again. The "What I remember" panel shows it.

**6. Why not a database?**
It is outside the 40% scope. Memory is enough for a prototype; the weakness is that sessions are lost on restart. A database is listed as future work.

**7. Is the chatbot "AI"?**
By default it is a rule-based expert system: colour tables with relationships from colour theory, plus pattern matching on the message. The original project also had an optional Claude integration, which I kept; it only runs if `ANTHROPIC_API_KEY` is set and falls back to the rules if it fails.

**8. Where does the colour knowledge come from?**
From the original `engine.py` tables: each colour has a matching bottom, shoes, accessory colour, and a named relationship (complementary, analogous, neutral contrast...) with a short reason. I added an alternative second choice per colour.

**9. How does it understand "navy blue shirt"?**
Regular expressions. A colour list (with aliases such as "burgundy" → maroon, "navy blue" → navy) and a clothing-word list are combined into a "colour + garment" pattern. Each clothing word belongs to a kind: top, bottom, dress, footwear or accessories.

**10. How does it handle follow-ups such as "what about brown shoes instead?"**
`engine.process()` checks rules in a fixed order. A colour next to a shoe word, with an outfit already in memory, is treated as a swap: the shoes colour is stored in `ctx.over` and everything else is kept.

**11. What happens with unrelated or incomplete messages?**
Unrelated: polite redirect ("I only help with outfits and colour matching"). Missing colour: the bot asks "What colour is the shirt?" and uses the next answer. Empty message: blocked in the browser and rejected with HTTP 422 by the server.

**12. What HTTP status codes do you use?**
200 success, 422 invalid input, 429 too many requests, 500 unexpected error. Every error returns `{"success": false, "error": "..."}`.

**13. How did you prevent security problems?**
Input length and format are validated; messages are drawn with `textContent`, so HTML in a message is never executed; a rate limiter stops casual flooding; the server logs only status and time, never message text; the API key is read from an environment variable, never stored in code.

**14. How did you test it?**
99 automated pytest tests (engine and API), a live Uvicorn server tested with curl, and 29 real-browser checks with Playwright. I tested all 17 colours in every occasion/season combination, bad input, 500 errors, and that it works with no API key.

**15. What are the limitations?**
Only 17 colours and a fixed set of garments; one main garment per conversation; keyword matching can misread unusual sentences; sessions are lost on restart; no accounts or saved wardrobe; and the live AI mode was tested only with mocks.

**16. What would you add in the remaining 60%?**
Accounts and a database for saved outfits, a wardrobe profile, photo upload with colour detection, machine-learning recommendations, an admin dashboard with analytics, and proper deployment.

**17. What does `uvicorn backend.main:app --reload` mean?**
Start Uvicorn, import the object `app` from the file `backend/main.py`, and restart automatically when the code changes.

**18. What is the difference between `GET /` and `POST /api/chat`?**
`GET` only fetches something (a page). `POST` sends data to be processed (the message) and returns the result.
