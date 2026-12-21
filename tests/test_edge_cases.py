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

# ---------- AI mode: lower-body items and dresses ----------
SKIRT = {
    'type': 'recommendation', 'kind': 'bottom', 'item': 'skirt', 'color': 'brown',
    'palette': [
        {'label': 'Your piece', 'name': 'brown', 'hex': '#7B4B2A'},
        {'label': 'Top', 'name': 'cream', 'hex': '#F3EAD3'},
        {'label': 'Shoes', 'name': 'tan', 'hex': '#C69C6D'},
        {'label': 'Extras', 'name': 'gold', 'hex': '#C9A227'},
    ],
    'partner': 'a cream blouse', 'footwear': 'tan ankle boots', 'accessories': 'a gold necklace',
    'relation': 'Warm monochrome', 'why': 'Cream is a lighter step in the same family.',
}


def test_ai_skirt_is_accepted_and_returns_tops():
    from backend.services.chatbot_service import llm_to_reply
    ctx = Context()

    reply = llm_to_reply(parse_llm_reply(json.dumps(SKIRT)), ctx)

    assert reply['type'] == 'recommendation'
    assert reply['recommendations']['tops'] == ['a cream blouse'] and 'bottoms' not in reply['recommendations']
    assert 'cream blouse' in reply['text']
    assert (ctx.colour, ctx.item, ctx.kind) == ('brown', 'skirt', 'bottom')


def test_ai_dress_returns_layers():
    from backend.services.chatbot_service import llm_to_reply
    dress = {**SKIRT, 'kind': 'dress', 'item': 'dress', 'partner': 'a denim jacket',
             'palette': [{**SKIRT['palette'][0], 'label': 'Your piece'}, {**SKIRT['palette'][1], 'label': 'Layer'}, *SKIRT['palette'][2:]]}

    reply = llm_to_reply(parse_llm_reply(json.dumps(dress)), Context())

    assert reply['recommendations']['layers'] == ['a denim jacket']


@pytest.mark.parametrize('change', [
    {'kind': 'hat'},                                    # unknown kind
    {'kind': 'top'},                                    # labels belong to 'bottom', not 'top'
    {'partner': ''},                                    # empty partner piece
])
def test_ai_parser_rejects_inconsistent_kind_labels_or_partner(change):
    with pytest.raises(AssertionError):
        parse_llm_reply(json.dumps({**SKIRT, **change}))

# ---------- AI assistant format: {"reply", "looks", "suggestions", "focus"} ----------
GOOD_LOOK = {
    'title': 'Smart casual',
    'pieces': [
        {'slot': 'Top', 'item': 'navy shirt', 'colour': 'navy', 'hex': '#1F2A4F'},
        {'slot': 'Bottom', 'item': 'khaki chinos', 'colour': 'khaki', 'hex': '#C3B091'},
        {'slot': 'Shoes', 'item': 'brown loafers', 'colour': 'brown', 'hex': '#7B4B2A'},
    ],
    'why': 'Navy and khaki contrast softly.', 'relation': 'Neutral contrast',
}
ASSISTANT = {'reply': 'Try navy with khaki.', 'looks': [GOOD_LOOK], 'suggestions': ['Make it formal'], 'focus': 'navy shirt'}


def test_assistant_reply_is_parsed_with_looks_and_suggestions():
    data = parse_llm_reply(json.dumps(ASSISTANT))

    assert data['reply'] == 'Try navy with khaki.' and data['focus'] == 'navy shirt'
    assert data['looks'][0]['pieces'][1]['item'] == 'khaki chinos' and data['suggestions'] == ['Make it formal']


def test_assistant_reply_without_looks_is_a_plain_answer():
    from backend.services.chatbot_service import llm_to_reply
    reply = llm_to_reply(parse_llm_reply(json.dumps({'reply': 'Navy suits most skin tones.'})), Context())

    assert reply['type'] == 'info' and reply['looks'] == [] and reply['suggestions'] == []


def test_assistant_reply_with_looks_gets_default_follow_ups():
    from backend.services.chatbot_service import llm_to_reply
    reply = llm_to_reply(parse_llm_reply(json.dumps({**ASSISTANT, 'suggestions': []})), Context())

    assert reply['type'] == 'recommendation' and len(reply['suggestions']) == 3


def test_bad_looks_are_dropped_instead_of_failing_the_whole_answer():
    broken = [
        'not a dict',
        {'title': 'No pieces', 'pieces': []},
        {'title': 'One piece only', 'pieces': [GOOD_LOOK['pieces'][0]]},
        {**GOOD_LOOK, 'pieces': [{**GOOD_LOOK['pieces'][0], 'hex': 'navy'}, GOOD_LOOK['pieces'][1], {'slot': 'Shoes'}]},
    ]

    data = parse_llm_reply(json.dumps({'reply': 'Here you go.', 'looks': broken}))

    assert len(data['looks']) == 1                                   # only the last look survives
    assert [p['hex'] for p in data['looks'][0]['pieces']] == ['#999999', '#C3B091']   # bad hex replaced, piece without item dropped


def test_looks_and_suggestions_are_capped():
    data = parse_llm_reply(json.dumps({'reply': 'x', 'looks': [GOOD_LOOK] * 7, 'suggestions': [f's{i}' for i in range(9)]}))

    assert len(data['looks']) == 3 and len(data['suggestions']) == 4


def test_plain_text_answer_from_the_model_is_still_used():
    data = parse_llm_reply('Wear navy with khaki.')

    assert data['reply'] == 'Wear navy with khaki.' and data['looks'] == []


@pytest.mark.parametrize('bad', [{'reply': ''}, {'reply': '   '}, {'reply': 42}])
def test_empty_assistant_reply_is_rejected(bad):
    with pytest.raises(AssertionError):
        parse_llm_reply(json.dumps(bad))


def test_full_ai_round_trip_returns_looks_and_focus(client, monkeypatch):
    from backend.services.chatbot_service import ChatbotService
    monkeypatch.setenv('GEMINI_API_KEY', 'fake-key')
    monkeypatch.setattr(ChatbotService, '_call_gemini', staticmethod(lambda system, msgs: json.dumps(ASSISTANT)))

    r = client.post('/api/chat', json={'message': 'what goes with my navy shirt?', 'session_id': 'ai1', 'occasion': 'formal'}).json()

    assert r['mode'] == 'ai' and r['type'] == 'recommendation' and r['response'] == 'Try navy with khaki.'
    assert r['looks'][0]['title'] == 'Smart casual' and r['context']['item'] == 'navy shirt' and r['context']['occasion'] == 'formal'


def test_ai_conversation_history_is_sent_to_the_model(client, monkeypatch):
    from backend.services.chatbot_service import ChatbotService
    seen = []
    monkeypatch.setenv('GEMINI_API_KEY', 'fake-key')
    monkeypatch.setattr(ChatbotService, '_call_gemini', staticmethod(lambda system, msgs: seen.append(list(msgs)) or json.dumps(ASSISTANT)))

    client.post('/api/chat', json={'message': 'I have a navy shirt', 'session_id': 'ai2'})
    client.post('/api/chat', json={'message': 'and shoes?', 'session_id': 'ai2'})

    assert [m['role'] for m in seen[1]] == ['user', 'assistant', 'user'] and seen[1][0]['content'] == 'I have a navy shirt'
