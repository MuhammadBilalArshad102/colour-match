"""Edge-case tests for the offline engine and LLM reply parser."""
import json

import pytest

from backend.engine import Context, process
from backend.services.chatbot_service import parse_llm_reply


VALID_RECOMMENDATION = {
    'type': 'recommendation',
    'item': 'shirt',
    'color': 'maroon',
    'palette': [
        {'label': 'Top', 'name': 'maroon', 'hex': '#7A1F3D'},
        {'label': 'Bottom', 'name': 'beige', 'hex': '#D8C3A5'},
        {'label': 'Shoes', 'name': 'brown', 'hex': '#7B4B2A'},
        {'label': 'Extras', 'name': 'gold', 'hex': '#C9A227'},
    ],
    'bottom': 'beige chinos',
    'footwear': 'brown loafers',
    'accessories': 'gold watch',
    'relation': 'Warm neutral',
    'why': 'Beige softens maroon.',
}


@pytest.mark.parametrize('message', ['', '   ', '\n\t', '🤖✨ — ???'])
def test_empty_or_unusual_engine_input_returns_info_without_changing_context(message):
    ctx = Context(colour='navy', item='shirt', occasion='formal')
    before = ctx.summary()

    reply = process(message, ctx)

    assert reply['type'] == 'info'
    assert ctx.summary() == before


def test_engine_normalizes_case_and_repeated_whitespace():
    ctx = Context()

    reply = process('  NAVY\t\tshirt!!! ', ctx)

    assert reply['type'] == 'recommendation'
    assert (ctx.colour, ctx.item, ctx.kind) == ('navy', 'shirt', 'top')


def test_reset_clears_piece_preferences_and_swaps():
    ctx = Context()
    process('navy shirt', ctx, {'occasion': 'formal', 'season': 'winter', 'gender': 'women'})
    ctx.swap('footwear', 'black')

    reply = process('start over', ctx)

    assert reply['type'] == 'info'
    assert ctx.summary() == {
        'item': None, 'colour': None, 'occasion': None, 'season': None, 'gender': None,
    }
    assert ctx.over == {} and ctx.pending_item == '' and ctx.pending_kind == ''


@pytest.mark.parametrize('raw', ['', '   ', '{"type":', '{"type": "question",}'])
def test_parser_rejects_empty_or_malformed_json(raw):
    with pytest.raises(json.JSONDecodeError):
        parse_llm_reply(raw)


def test_parser_accepts_json_in_a_markdown_fence():
    raw = '```json\n' + json.dumps(VALID_RECOMMENDATION) + '\n```'

    assert parse_llm_reply(raw) == VALID_RECOMMENDATION


@pytest.mark.parametrize('data', [
    {'type': 'question', 'text': ''},
    {'type': 'question', 'text': 42},
    {'type': 'unknown', 'text': 'hello'},
])
def test_parser_rejects_invalid_reply_types_or_question_text(data):
    with pytest.raises(AssertionError):
        parse_llm_reply(json.dumps(data))


def test_parser_rejects_missing_required_recommendation_fields():
    with pytest.raises(KeyError):
        parse_llm_reply('{"type":"recommendation"}')


@pytest.mark.parametrize('palette', [
    [],
    [
        {'label': 'Top', 'name': 'maroon', 'hex': '#7A1F3D'},
        {'label': 'Wrong label', 'name': 'beige', 'hex': '#D8C3A5'},
        {'label': 'Shoes', 'name': 'brown', 'hex': '#7B4B2A'},
        {'label': 'Extras', 'name': 'gold', 'hex': '#C9A227'},
    ],
    [
        {'label': 'Top', 'name': 'maroon', 'hex': '#7A1F3D'},
        {'label': 'Bottom', 'name': 'beige', 'hex': 'beige'},
        {'label': 'Shoes', 'name': 'brown', 'hex': '#7B4B2A'},
        {'label': 'Extras', 'name': 'gold', 'hex': '#C9A227'},
    ],
])
def test_parser_rejects_invalid_recommendation_palettes(palette):
    data = {**VALID_RECOMMENDATION, 'palette': palette}

    with pytest.raises(AssertionError):
        parse_llm_reply(json.dumps(data))
