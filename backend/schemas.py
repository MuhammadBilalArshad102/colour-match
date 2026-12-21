"""Pydantic models: they define (and automatically validate) what goes into and out of the API."""
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

MAX_MESSAGE_LENGTH = 800
ALLOWED = {'occasion': {'', 'casual', 'formal', 'party'}, 'season': {'', 'summer', 'winter'}, 'gender': {'', 'men', 'women'}}


# ----------------------------- request -----------------------------
class ChatRequest(BaseModel):
    message: str = Field(..., description='What the user typed.')
    session_id: str = Field('default', min_length=1, max_length=64, pattern=r'^[A-Za-z0-9_\-]+$',
                            description='Identifies one conversation. The browser creates a new one for every chat.')
    occasion: Optional[str] = Field(None, description="'casual', 'formal', 'party' or '' (clear). Optional.")
    season: Optional[str] = Field(None, description="'summer', 'winter' or '' (clear). Optional.")
    gender: Optional[str] = Field(None, description="'men', 'women' or '' (clear). Optional.")

    model_config = {'json_schema_extra': {'examples': [{'message': 'I have a navy blue shirt', 'session_id': 'session_123'}]}}

    @field_validator('message')
    @classmethod
    def check_message(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError('Please type a message, for example "navy blue shirt".')
        if len(v) > MAX_MESSAGE_LENGTH:
            raise ValueError(f'Your message is too long. Please keep it under {MAX_MESSAGE_LENGTH} characters.')
        return v

    @field_validator('occasion', 'season', 'gender')
    @classmethod
    def check_pref(cls, v, info):
        if v is None:
            return v
        v = v.strip().lower()
        if v not in ALLOWED[info.field_name]:
            raise ValueError(f"'{v}' is not a valid {info.field_name}. Use one of: {', '.join(sorted(x for x in ALLOWED[info.field_name] if x))}.")
        return v


class ResetRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=64, pattern=r'^[A-Za-z0-9_\-]+$')


# ----------------------------- response -----------------------------
class PaletteColour(BaseModel):
    label: str          # 'Your piece', 'Bottom', 'Shoes', 'Extras'
    name: str
    hex: str            # '#RRGGBB'


class Recommendations(BaseModel):
    bottoms: Optional[List[str]] = None   # filled when the user's piece is a top
    tops: Optional[List[str]] = None      # filled when the user's piece is a bottom (jeans, skirt ...)
    layers: Optional[List[str]] = None    # filled when the user's piece is a dress
    shoes: List[str] = []
    accessories: List[str] = []
    relation: str = ''                    # e.g. 'Complementary'
    why: str = ''                         # explanation of the colour combination


class Piece(BaseModel):
    slot: str           # 'Top', 'Bottom', 'Shoes', 'Bag' ...
    item: str           # 'navy oxford shirt'
    colour: str         # 'navy'
    hex: str            # '#RRGGBB'


class Look(BaseModel):
    """One complete outfit idea from the AI assistant."""
    title: str
    pieces: List[Piece]
    why: str = ''
    relation: str = ''


class ConversationContext(BaseModel):
    """What the bot currently remembers - shown to the user in the 'What I remember' panel."""
    item: Optional[str] = None
    colour: Optional[str] = None
    occasion: Optional[str] = None
    season: Optional[str] = None
    gender: Optional[str] = None


class ChatResponse(BaseModel):
    success: bool = True
    session_id: str
    type: Literal['recommendation', 'question', 'info']
    response: str
    recommendations: Optional[Recommendations] = None
    palette: List[PaletteColour] = []
    looks: List[Look] = []                # AI mode: 1-3 outfit ideas
    context: ConversationContext
    suggestions: List[str] = []
    mode: Literal['offline', 'ai', 'offline-fallback'] = 'offline'


class ErrorResponse(BaseModel):
    success: bool = False
    error: str


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    mode: str
    provider: str = 'none'      # 'gemini', 'claude' or 'none'
    active_sessions: int


class ResetResponse(BaseModel):
    success: bool = True
    message: str
