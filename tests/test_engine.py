"""Unit tests for the recommendation engine (no web server involved)."""
import re
import pytest
from backend import engine
from backend.engine import Context, process

HEX = re.compile(r'^#[0-9A-Fa-f]{6}$')


def ask(*messages, ctx=None):
    ctx = ctx or Context()
    reply = None
    for m in messages:
        reply = process(m, ctx)
    return reply, ctx


def test_recognises_colour_and_garment():
    r, ctx = ask('I have a maroon shirt')
    assert (ctx.colour, ctx.item, ctx.kind) == ('maroon', 'shirt', 'top')
    assert r['type'] == 'recommendation' and 'Beige' in r['recommendations']['bottoms'][0]


@pytest.mark.parametrize('said,colour', [('burgundy shirt', 'maroon'), ('navy blue shirt', 'navy'), ('dark blue shirt', 'navy'),
                                         ('gray hoodie', 'grey'), ('light blue shirt', 'blue'), ('charcoal sweater', 'grey')])
def test_colour_aliases(said, colour):
    assert ask(said)[1].colour == colour


def test_bottom_wear_gets_a_top_suggestion():
    r, ctx = ask('black jeans')
    assert ctx.kind == 'bottom' and 'tops' in r['recommendations'] and r['recommendations'].get('bottoms') is None


def test_dress_gets_a_layer_suggestion():
    r, _ = ask('red dress')
    assert 'layers' in r['recommendations']


def test_shoes_and_accessories_always_present():
    r, _ = ask('olive jacket')
    assert r['recommendations']['shoes'] and r['recommendations']['accessories']


def test_occasion_changes_the_outfit():
    assert 'tailored trousers' in ask('navy shirt for formal')[0]['recommendations']['bottoms'][0].lower()
    assert 'slim-fit' in ask('navy shirt for a party')[0]['recommendations']['bottoms'][0].lower()
    assert 'chinos or jeans' in ask('navy shirt casual')[0]['recommendations']['bottoms'][0].lower()


def test_season_changes_the_outfit():
    w = ask('navy shirt winter')[0]['recommendations']
    s = ask('navy shirt summer')[0]['recommendations']
    assert 'Wool-blend' in w['bottoms'][0] and 'A knit scarf' in w['accessories']
    assert 'Lightweight' in s['bottoms'][0] and 'Sunglasses' in s['accessories']


def test_follow_up_remembers_garment():
    r, ctx = ask('navy shirt', 'what about brown shoes instead?')
    assert ctx.colour == 'navy' and r['recommendations']['shoes'] == ['Brown sneakers']
    assert r['recommendations']['relation'] == 'Your change'


def test_follow_up_changes_occasion_and_keeps_the_swap():
    r, ctx = ask('navy shirt', 'brown shoes instead', 'make it formal')
    assert ctx.occasion == 'formal' and r['recommendations']['shoes'] == ['Brown leather loafers']


def test_follow_up_with_only_a_colour_keeps_the_garment():
    r, ctx = ask('navy shirt', 'what about red?')
    assert (ctx.colour, ctx.item) == ('red', 'shirt')


def test_swap_the_bottom_colour():
    r, ctx = ask('navy shirt', 'what about beige pants instead?')
    assert ctx.colour == 'navy' and r['recommendations']['bottoms'][0].lower().startswith('beige')


def test_another_option_changes_the_answer():
    first, ctx = ask('navy shirt')
    second = process('show another option', ctx)
    assert first['recommendations']['bottoms'][0] != second['recommendations']['bottoms'][0]


def test_explain_follow_up():
    r, _ = ask('maroon shirt', 'why does this work?')
    assert r['text'].startswith('Why this works')


def test_missing_colour_asks_a_question_then_uses_the_answer():
    r, ctx = ask('I have a shirt')
    assert r['type'] == 'question' and 'colour' in r['text'].lower()
    r = process('olive', ctx)
    assert r['type'] == 'recommendation' and ctx.item == 'shirt' and ctx.colour == 'olive'


def test_unknown_input_is_handled_politely():
    r, _ = ask('what is the capital of France?')
    assert r['type'] == 'info' and 'outfits and colour' in r['text']


def test_greeting_thanks_help_and_reset():
    assert ask('hello')[0]['type'] == 'info'
    assert ask('what can you do?')[0]['type'] == 'info'
    assert ask('thanks!')[0]['type'] == 'info'
    r, ctx = ask('navy shirt', 'start over')
    assert not ctx.has_piece and r['type'] == 'info'


def test_follow_up_without_context_asks_for_details():
    assert ask('make it formal')[0]['type'] == 'question'


@pytest.mark.parametrize('colour', sorted(engine.C))
@pytest.mark.parametrize('kind_word', ['shirt', 'jeans', 'dress'])
def test_every_colour_every_kind_gives_valid_output(colour, kind_word):
    """Catches missing data (e.g. a colour without hex) for every combination."""
    for occ in ('casual', 'formal', 'party'):
        for sea in ('', 'summer', 'winter'):
            for gen in ('', 'women'):
                ctx = Context(occasion=occ, season=sea, gender=gen)
                r = process(f'{colour} {kind_word}', ctx)
                assert r['type'] == 'recommendation'
                assert len(r['palette']) == 4 and all(HEX.match(p['hex']) for p in r['palette']), r['palette']
                assert r['recommendations']['shoes'] and r['recommendations']['accessories']


@pytest.mark.parametrize('said', ['Who won the cricket match?', 'why is the sky blue', 'tell me a joke', 'what is the weather today'])
def test_unrelated_questions_never_become_outfits_even_mid_conversation(said):
    assert ask(said)[0]['type'] == 'info'
    r, ctx = ask('navy shirt', said)
    assert r['type'] == 'info' and ctx.colour == 'navy'      # and the outfit in memory is untouched
