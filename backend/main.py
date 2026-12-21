"""Colour Match - FastAPI application.

Run from the project root:
    python -m uvicorn backend.main:app --reload
Then open http://127.0.0.1:8000   (interactive API docs: http://127.0.0.1:8000/docs)
"""
import logging
import os
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# Load GEMINI_API_KEY / ANTHROPIC_API_KEY from the .env file in the project root (if it exists).
# This must run BEFORE the chatbot service is created, because the service reads os.environ.
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / '.env')
except ImportError:                                           # python-dotenv missing: real environment variables still work
    pass

from .schemas import ChatRequest, ChatResponse, ErrorResponse, HealthResponse, ResetRequest, ResetResponse
from .services.chatbot_service import ChatbotService

VERSION = '1.0.0'
FRONTEND_DIR = Path(__file__).resolve().parent.parent / 'frontend'
RATE_PER_MIN = int(os.environ.get('RATE_LIMIT_PER_MIN', '30'))

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
log = logging.getLogger('colourmatch')

app = FastAPI(
    title='Colour Match API',
    description='Outfit and colour-combination recommender chatbot. Rule-based offline engine, optional Claude AI mode.',
    version=VERSION,
)
app.mount('/static', StaticFiles(directory=FRONTEND_DIR / 'static'), name='static')   # CSS, JS, images
chatbot = ChatbotService()                                                              # one shared service (holds sessions)


# ----------------------------- simple rate limiter (casual misuse only) -----------------------------
class RateLimiter:
    def __init__(self, per_minute: int):
        self.per_minute, self.hits = per_minute, defaultdict(deque)

    def check(self, key: str) -> None:
        now, q = time.time(), self.hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= self.per_minute:
            raise HTTPException(status_code=429, detail='You are sending messages too fast. Wait a moment and try again.')
        q.append(now)


limiter = RateLimiter(RATE_PER_MIN)


# ----------------------------- error handling: every error is {"success": false, "error": "..."} -----------------------------
@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    err = exc.errors()[0]
    where = str(err['loc'][-1]) if err['loc'] else 'request'
    msg = err['msg'].removeprefix('Value error, ')
    if err['type'] in ('missing', 'json_invalid', 'model_attributes_type'):
        msg = "The request must be JSON with a 'message' field, e.g. {\"message\": \"navy shirt\"}."
    elif err['type'] != 'value_error':
        msg = f"Invalid '{where}': {msg}"
    return JSONResponse(status_code=422, content={'success': False, 'error': msg})


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={'success': False, 'error': str(exc.detail)})


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    log.exception('Unhandled error on %s', request.url.path)
    return JSONResponse(status_code=500, content={'success': False, 'error': 'Something went wrong on our side. Please try again.'})


@app.middleware('http')
async def log_requests(request: Request, call_next):
    t0 = time.time()
    response = await call_next(request)
    if request.url.path.startswith('/api'):                       # log status and timing only, never message text
        log.info('%s %s -> %s (%d ms)', request.method, request.url.path, response.status_code, (time.time() - t0) * 1000)
    return response


# ----------------------------- pages -----------------------------
@app.get('/', summary='Home page', response_class=FileResponse)
def home_page():
    return FileResponse(FRONTEND_DIR / 'index.html')


@app.get('/chat', summary='Chatbot page', response_class=FileResponse)
def chat_page():
    return FileResponse(FRONTEND_DIR / 'chat.html')


@app.get('/intro', summary='SmartStyle intro', response_class=FileResponse)
def intro_page():
    return FileResponse(FRONTEND_DIR / 'intro.html')


# ----------------------------- API -----------------------------
@app.get('/api/health', response_model=HealthResponse, summary='Backend status')
def health():
    return HealthResponse(status='ok', service='Colour Match', version=VERSION,
                          mode='ai' if chatbot.ai_enabled() else 'offline', provider=chatbot.ai_provider(),
                          active_sessions=len(chatbot.store))


@app.post('/api/chat', response_model=ChatResponse, response_model_exclude_none=True,
          responses={422: {'model': ErrorResponse}, 429: {'model': ErrorResponse}, 500: {'model': ErrorResponse}},
          summary='Send a message to the chatbot')
def chat(body: ChatRequest, request: Request):
    limiter.check(request.client.host if request.client else 'unknown')
    return chatbot.handle(body)


@app.post('/api/chat/reset', response_model=ResetResponse, responses={422: {'model': ErrorResponse}}, summary='Start a new chat')
def reset_chat(body: ResetRequest):
    chatbot.reset(body.session_id)
    return ResetResponse(message='Conversation cleared.')
