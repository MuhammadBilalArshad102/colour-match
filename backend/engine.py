"""Colour Match - rule-based recommendation engine (works offline, no API key needed).

HOW THIS FILE IS ORGANISED
  1. DATA TABLES   - the original colour tables from the first version of the project (unchanged).
  2. EXTRA DATA    - a few extra colour names, alternative colours and word lists.
  3. Context       - a small object that remembers the conversation for ONE chat session.
  4. process()     - reads a message, updates the context, returns a reply dictionary.

The engine knows nothing about FastAPI or the web: it only takes text in and gives a dict out.
That makes it easy to test and easy to explain in a viva.
"""
import re
from dataclasses import dataclass, field
from typing import NamedTuple

# ============================================================================
# 1. ORIGINAL DATA TABLES (kept exactly as in the first version of the project)
# ============================================================================
# colour: (hex, bottom, shoes, accessory colour, accessories, relationship, why)
C = {
 'maroon': ('#7A1F3D','beige','brown','gold','a gold-tone watch and a brown leather belt','Warm neutral','Beige softens the depth of maroon without competing with it. Brown and gold stay in the same warm family, so the whole look feels planned.'),
 'navy': ('#1F2A4F','khaki','brown','silver','a silver watch and a brown belt','Neutral contrast','Navy is a deep neutral, and khaki adds a lighter, warmer tone beside it. Brown leather ties the two together.'),
 'black': ('#15131C','light grey','white','silver','a silver chain or watch','Monochrome contrast','Black pairs with every tone, and light grey gives a clear step down in brightness. White shoes add a crisp finishing point.'),
 'white': ('#F4F2F8','navy','tan','tan','a tan belt and a slim watch','Classic contrast','White is a clean base, so deep navy gives strong contrast. Tan accents add warmth without adding more colours.'),
 'grey': ('#8A8F98','black','white','silver','a black belt and a silver watch','Neutral on neutral','Grey sits between light and dark, so black deepens it. White shoes keep the outfit fresh.'),
 'beige': ('#D8C3A5','navy','brown','gold','a brown belt and a gold-tone watch','Light-dark contrast','Beige is light and warm, so navy gives it depth. Both are neutrals, which keeps the look easy to wear.'),
 'olive': ('#6B7A3A','cream','brown','gold','a brown leather belt and a canvas bag','Earthy analogous','Olive and cream both come from the earthy side of the colour wheel, so they blend smoothly. Brown shoes continue that natural tone.'),
 'mustard': ('#D4A017','navy','brown','silver','a silver watch and a brown belt','Complementary','Yellow and deep blue sit opposite each other on the colour wheel, so navy makes mustard stand out. Brown keeps the base warm.'),
 'red': ('#C62828','black','black','silver','a black belt and simple silver jewellery','Bold with a neutral anchor','Red is a strong colour, so black keeps the rest quiet and lets red lead. Silver accents stay simple.'),
 'blue': ('#2F6FDB','khaki','white','tan','a tan belt and a light watch','Complementary','Orange tones sit opposite blue, and khaki carries a soft hint of that warmth. White shoes keep it light.'),
 'green': ('#2E7D4F','cream','brown','gold','a brown belt and a gold-tone watch','Soft neutral','Cream lightens deep green and avoids a clash. Brown and gold are natural partners for green.'),
 'pink': ('#E88FAE','grey','white','silver','a silver watch or delicate silver jewellery','Soft neutral','Grey calms the sweetness of pink and keeps the outfit balanced. White shoes keep the palette light.'),
 'brown': ('#7B4B2A','cream','tan','gold','a gold-tone watch and a tan belt','Warm monochrome','Cream is a lighter step in the same warm family as brown. Tan shoes add one more close tone.'),
 'purple': ('#6A3FA0','grey','black','gold','a black belt and a gold-tone watch','Neutral with a warm accent','Grey keeps purple as the star of the outfit. Gold sits opposite purple on the wheel, so a small touch adds contrast.'),
 'teal': ('#1F7A7A','cream','brown','gold','a brown belt and a gold-tone watch','Warm contrast','Teal is cool, and cream adds a warm, light balance. Gold and brown add warmth in small amounts.'),
 'orange': ('#E8751A','navy','white','silver','a silver watch and a navy belt','Complementary','Orange and blue are opposites on the colour wheel, so navy makes orange look vivid. White shoes keep it clean.'),
 'yellow': ('#F2C230','denim','white','silver','a silver watch and a light bag','Complementary','Yellow stands out against blue tones, and denim brings that blue in a relaxed way. White shoes keep it bright.'),
}
ALIAS = {'burgundy':'maroon','wine':'maroon','dark blue':'navy','gray':'grey','tan':'brown','cream':'beige','khaki':'beige',
         'lilac':'purple','violet':'purple','sky blue':'blue','light blue':'blue'}
HEX = {'tan':'#B88A5A','gold':'#C9A227','silver':'#BFC3C9','light grey':'#C9CCD1','cream':'#F1EAD8','khaki':'#C3B091','denim':'#3B5B8C'}
NEUTRAL = {'black','white','grey','beige','brown','navy','cream','tan','khaki'}
BT = {'formal':('tailored trousers','tailored trousers or a midi skirt'),'casual':('chinos or jeans','jeans or a straight skirt'),'party':('slim-fit trousers','a satin skirt or sleek trousers')}
ST = {'formal':('leather loafers','leather loafers or block heels'),'casual':('sneakers','sneakers or flats'),'party':('polished boots','heeled sandals or polished boots')}
OCC_NOTE = {'formal':'The structured pieces keep it formal.','party':'Sleeker cuts and polished finishes lift it for the evening.','casual':'Relaxed cuts keep it easy for daily wear.'}


# ============================================================================
# 2. EXTRA DATA (added in the FastAPI version)
# ============================================================================
ALIAS.update({'navy blue': 'navy', 'charcoal': 'grey', 'off white': 'white', 'turquoise': 'teal', 'lavender': 'purple',
              'peach': 'orange', 'emerald': 'green', 'coral': 'pink', 'denim': 'blue', 'rust': 'orange'})
HEX.update({'grey': '#8A8F98', 'olive': '#6B7A3A', 'green': '#2E7D4F'})

# A second suggestion per colour: colour -> (alternative bottom, alternative shoes)
ALT = {'maroon': ('grey', 'black'), 'navy': ('light grey', 'white'), 'black': ('denim', 'grey'), 'white': ('khaki', 'brown'),
       'grey': ('navy', 'black'), 'beige': ('olive', 'white'), 'olive': ('khaki', 'tan'), 'mustard': ('denim', 'white'),
       'red': ('grey', 'white'), 'blue': ('white', 'tan'), 'green': ('khaki', 'white'), 'pink': ('denim', 'white'),
       'brown': ('khaki', 'white'), 'purple': ('black', 'white'), 'teal': ('white', 'tan'), 'orange': ('denim', 'brown'),
       'yellow': ('white', 'tan')}

# When the user's piece is a BOTTOM we recommend a TOP; when it is a DRESS we recommend a layer.
TT = {'formal': ('crisp shirt', 'tailored shirt or blouse'), 'casual': ('shirt or tee', 'tee or relaxed blouse'),
      'party': ('fitted shirt', 'satin top or fitted blouse')}
LT = {'formal': 'tailored blazer', 'casual': 'light cardigan or jacket', 'party': 'sleek jacket or shawl'}
SEA_NOTE = {'summer': 'Light, breathable fabrics keep you cool.', 'winter': 'Heavier fabrics and a layer keep you warm.'}

# Word lists: every clothing word belongs to exactly one "kind".
WORDS = {
    'top': ['t-shirt', 'tshirt', 'shirt', 'kurta', 'kurti', 'kameez', 'jacket', 'hoodie', 'sweater', 'sweatshirt', 'top',
            'blazer', 'overcoat', 'coat', 'polo', 'cardigan', 'blouse', 'waistcoat'],
    'bottom': ['pants', 'pant', 'trousers', 'jeans', 'chinos', 'skirt', 'shorts', 'shalwar', 'leggings', 'joggers'],
    'dress': ['dress', 'gown', 'abaya', 'saree', 'sari', 'lehenga', 'lehnga', 'lehanga', 'sharara', 'gharara', 'frock'],
    'footwear': ['shoes', 'shoe', 'footwear', 'sneakers', 'boots', 'loafers', 'heels', 'sandals', 'flats'],
    'accessories': ['accessories', 'accessory', 'watch', 'belt', 'bag', 'scarf', 'jewellery', 'jewelry', 'sunglasses'],
}
KIND_OF = {w: kind for kind, words in WORDS.items() for w in words}
PARTNER = {'top': ('bottoms', 'Bottom'), 'bottom': ('tops', 'Top'), 'dress': ('layers', 'Layer')}  # (response key, label)

OCCASIONS = {'formal': r'formal|office|interview|meeting|business|professional',
             'party': r'party|dinner|date night|night out|club|celebration|wedding|walima|mehndi|barat|baraat|shaadi|eid|evening',
             'casual': r'casual|everyday|daily|college|university|campus|weekend|relaxed'}
SEASONS = {'summer': r'summer|hot|sunny', 'winter': r'winter|cold|chilly|snowy'}
GENDERS = {'women': r"women|woman|womens|women's|girl|female|ladies|womenswear", 'men': r"men|man|mens|men's|boy|male|menswear"}

ETHNIC = {'saree', 'sari', 'lehenga', 'lehnga', 'lehanga', 'sharara', 'gharara'}   # festive pieces get festive advice
COMPANION_RX = re.compile(r'\b(husband|hubby|fiance|wife)\b')
MATCH_RX = re.compile(r'\b(wear|match|matching|coordinate)\b')
EVENT_RX = re.compile(r'\b(walima|mehndi|barat|baraat|shaadi|wedding|eid)\b')
ASK_WEAR_RX = re.compile(r'\bwhat (should|can|do) i wear\b')

def _alt(words):
    """Join words into a regex alternation, longest first so 'navy blue' wins over 'navy'."""
    return '|'.join(sorted((re.escape(w) for w in words), key=len, reverse=True))

COLOUR_RX = re.compile(r'\b(' + _alt(list(C) + list(ALIAS)) + r')\b')
ITEM_RX = re.compile(r'\b(' + _alt(KIND_OF) + r')\b')
# "navy shirt", "navy cotton shirt", "brown shoes"  ->  colour + (optional filler word) + clothing word
PAIR_RX = re.compile(r'\b(' + _alt(list(C) + list(ALIAS)) + r')\s+(?:[a-z-]+\s+)?(' + _alt(KIND_OF) + r')\b')
GREET_RX = re.compile(r'^\s*(hi|hello|hey|salam|assalam\w*|good (morning|afternoon|evening))\b')
THANKS_RX = re.compile(r'\b(thanks|thank you|thx|awesome|perfect|great)\b')
HELP_RX = re.compile(r'\b(help|what can you do|how does (this|it) work|who are you)\b')
RESET_RX = re.compile(r'\b(start over|reset|new chat|begin again)\b')
EXPLAIN_RX = re.compile(r'\b(why (does|do|is|are|did)? ?(this|it|that|these|they)|explain (this|it|that|the|why)|how come|the reason)\b')
MORE_RX = re.compile(r'\b(another|other options?|more options?|different|something else|alternatives?)\b')
FOLLOW_RX = re.compile(r'\b(what about|how about|instead|rather|swap|change|try|switch|replace)\b')
TOPIC_RX = re.compile(r'\b(outfit|wear|wearing|clothes|wardrobe|colou?rs?|style|combination|goes? with|matching|pairs? with|looks? good)\b')


# ============================================================================
# 3. CONVERSATION CONTEXT
# ============================================================================
class Pair(NamedTuple):
    colour: str
    kind: str
    word: str


@dataclass
class Context:
    """Everything the bot remembers about ONE chat session."""
    colour: str = ''          # colour of the piece the user owns, e.g. 'navy'
    item: str = ''            # clothing word, e.g. 'shirt'
    kind: str = 'top'         # top | bottom | dress
    over: dict = field(default_factory=dict)   # colours the user swapped in: partner / footwear / accessories
    last_change: str = ''     # which slot the user changed last
    alt: bool = False         # True when the user asked for "another option"
    occasion: str = ''        # '' means "not chosen yet"
    season: str = ''
    gender: str = ''
    pending_item: str = ''    # garment the user named but without a colour (we asked for the colour)
    pending_kind: str = ''
    companion: str = ''       # set while the chat is about what a husband / wife should wear

    @property
    def has_piece(self):
        return bool(self.colour)

    def set_piece(self, colour, item, kind):
        self.colour, self.item, self.kind = colour, item, kind
        self.over, self.last_change, self.alt = {}, '', False
        self.pending_item = self.pending_kind = self.companion = ''

    def swap(self, slot, colour):
        """The user changed one part of the outfit (slot = partner | footwear | accessories)."""
        self.over[slot], self.last_change = colour, slot

    def clear(self):
        self.__init__()

    def summary(self):
        """Small dict shown to the user ('what I remember')."""
        return {'item': f'{self.colour} {self.item}' if self.has_piece else None, 'colour': self.colour or None,
                'occasion': self.occasion or None, 'season': self.season or None, 'gender': self.gender or None}


# ============================================================================
# 4. THE ENGINE
# ============================================================================
def hex_of(name):
    return HEX.get(name) or (C[name][0] if name in C else '#999999')

def cap(s):
    return s[:1].upper() + s[1:]

def find_pairs(t):
    return [Pair(ALIAS.get(m.group(1), m.group(1)), KIND_OF[m.group(2)], m.group(2)) for m in PAIR_RX.finditer(t)]

def detect_prefs(t, ctx):
    """Look for occasion / season / gender words. Updates the context. Returns True if any was mentioned."""
    mentioned = False
    for attr, table in (('occasion', OCCASIONS), ('season', SEASONS), ('gender', GENDERS)):
        for value, rx in table.items():
            if re.search(r'\b(' + rx + r')\b', t):
                setattr(ctx, attr, value); mentioned = True; break
    return mentioned

def examples_reply(text, suggestions=None):
    return {'type': 'question', 'text': text, 'recommendations': None, 'palette': [],
            'suggestions': suggestions or ['I have a navy blue shirt', 'Maroon kurta for a party', 'What goes with black jeans?', 'Olive jacket for winter']}

def build_ethnic(ctx, explain=False):
    """Saree / lehenga / sharara: a blouse or dupatta, festive shoes and jewellery instead of jackets and sneakers."""
    over, occ = ctx.over, ctx.occasion or 'party'
    bn = over.get('partner', 'green' if ctx.alt else 'gold')
    sn, an = over.get('footwear', 'gold'), over.get('accessories', 'gold')
    piece = 'blouse' if ctx.item in ('saree', 'sari') else 'blouse or dupatta'
    if ctx.season == 'winter': partner = f'{bn} velvet {piece} and a warm shawl'
    elif ctx.season == 'summer': partner = f'light {bn} chiffon or organza {piece}'
    else: partner = f'{bn} {piece}'
    shoes = f"{sn} {'heels or khussas' if occ != 'casual' else 'flat khussas'}"
    acc = [f'{an} earrings', 'bangles' if occ != 'casual' else 'a few thin bangles']
    why = f'{cap(bn)} stands out against {ctx.colour} while {ctx.colour} stays the main colour.'
    if ctx.season: why += ' ' + SEA_NOTE[ctx.season]
    text = f'Why this works: {why}' if explain else f'For your {ctx.colour} {ctx.item}, try a {partner} with {shoes}. {why}'
    palette = [{'label': 'Your piece', 'name': ctx.colour, 'hex': C[ctx.colour][0]}, {'label': 'Layer', 'name': bn, 'hex': hex_of(bn)},
               {'label': 'Shoes', 'name': sn, 'hex': hex_of(sn)}, {'label': 'Extras', 'name': an, 'hex': hex_of(an)}]
    return {'type': 'recommendation', 'text': text, 'palette': palette,
            'suggestions': ['What about winter?' if ctx.season != 'winter' else 'What about summer?', 'Show another option', 'Why does this work?'],
            'recommendations': {'layers': [cap(partner)], 'shoes': [cap(shoes)], 'accessories': [cap(x) for x in acc],
                                'relation': 'Festive accent', 'why': why}}

def companion_reply(ctx):
    """What a husband / wife can wear to coordinate with the user's piece."""
    colour, party = ctx.colour, (ctx.occasion or 'party') != 'casual'
    base = 'navy' if colour in ('white', 'beige') else 'ivory'
    warm = ' with a warm shawl' if ctx.season == 'winter' else ''
    if ctx.companion == 'wife':
        outfit = f"an {base} {'festive suit' if party else 'kurta'}" if base == 'ivory' else f"a {base} {'festive suit' if party else 'kurta'}"
        accent = f'a {colour} dupatta'
    else:
        outfit = f"{'an' if base == 'ivory' else 'a'} {base} {'sherwani or kurta with a waistcoat' if party else 'kurta or shirt'}"
        accent = f"a {colour} pocket square or stole"
    who = 'wife' if ctx.companion == 'wife' else 'husband'
    text = (f'To match your {colour} {ctx.item}, your {who} can wear {outfit}{warm}, plus {accent}. '
            f'The {base} base lets your {colour} stand out, and the small {colour} detail ties you together.')
    return dict(examples_reply(text, ['What about winter?', 'What shoes suit this?']), type='info')

def build_recommendation(ctx, explain=False, assumed=False):
    """Turn the context into the full outfit answer."""
    if ctx.item in ETHNIC:
        return build_ethnic(ctx, explain)
    d, over = C[ctx.colour], ctx.over
    occ, gi = ctx.occasion or 'casual', 1 if ctx.gender == 'women' else 0
    fab = 'lightweight ' if ctx.season == 'summer' else 'wool-blend ' if ctx.season == 'winter' else ''
    key, label = PARTNER[ctx.kind]
    alt_b, alt_s = ALT[ctx.colour]
    # primary and secondary colour for the partner piece and the shoes ("another option" swaps them)
    b1, b2 = (alt_b, d[1]) if ctx.alt else (d[1], alt_b)
    s1, s2 = (alt_s, d[2]) if ctx.alt else (d[2], alt_s)
    bn, sn, an = over.get('partner', b1), over.get('footwear', s1), over.get('accessories', d[3])

    # partner piece (bottom for a top, top for a bottom, layer for a dress)
    style = {'top': BT[occ][gi], 'bottom': TT[occ][gi], 'dress': LT[occ]}[ctx.kind]
    partner = [f'{fab}{bn} {style}'] + ([] if 'partner' in over else [f'{fab}{b2} {style}'])
    # shoes
    shoe_type = 'ankle boots' if ctx.season == 'winter' and occ == 'casual' else ST[occ][gi]
    shoes = [f'{sn} {shoe_type}'] + ([] if 'footwear' in over else [f'{s2} {shoe_type}'])
    # accessories
    acc = [f'{an} accessories (belt, watch strap or bag)'] if 'accessories' in over else [a.strip() for a in d[4].split(' and ')]
    if ctx.season == 'winter': acc.append('a knit scarf')
    if ctx.season == 'summer': acc.append('sunglasses')
    if ctx.gender == 'women': acc.append('small earrings')

    palette = [{'label': 'Your piece', 'name': ctx.colour, 'hex': d[0]}, {'label': label, 'name': bn, 'hex': hex_of(bn)},
               {'label': 'Shoes', 'name': sn, 'hex': hex_of(sn)}, {'label': 'Extras', 'name': an, 'hex': hex_of(an)}]

    # explanation
    why, rel = d[6] + ' ' + OCC_NOTE[occ], d[5]
    if ctx.season: why += ' ' + SEA_NOTE[ctx.season]
    if over and ctx.last_change in over:
        c = over[ctx.last_change]
        slot = {'partner': label.lower(), 'footwear': 'shoes', 'accessories': 'accessories'}[ctx.last_change]
        tail = 'is a neutral, so it keeps the look calm.' if c in NEUTRAL else 'is a stronger colour, so keep the rest of the outfit simple.'
        why, rel = f'Using {c} {slot} as you asked. {cap(c)} {tail} {OCC_NOTE[occ]}', 'Your change'

    if explain:
        text = f'Why this works ({rel.lower()}): {why}'
    else:
        text = f'For your {ctx.colour} {ctx.item}, try {partner[0]}. {why}'
        if assumed: text = 'I am treating it as a top; say so if it is a bottom. ' + text
        if not ctx.occasion: text += ' I assumed a casual occasion; say formal or party to change it.'

    other_occ = 'formal' if occ != 'formal' else 'party'
    suggestions = [f'Make it {other_occ}', 'What about winter?' if ctx.season != 'winter' else 'What about summer?',
                   f"What about {'black' if sn == 'white' else 'white'} shoes instead?", 'Show another option', 'Why does this work?']
    return {'type': 'recommendation', 'text': text, 'palette': palette, 'suggestions': suggestions,
            'recommendations': {key: [cap(x) for x in partner], 'shoes': [cap(x) for x in shoes],
                                'accessories': [cap(x) for x in acc], 'relation': rel, 'why': why}}

def process(text, ctx, prefs=None):
    """Read one user message, update `ctx`, and return a reply dict (type: question | info | recommendation).

    prefs: optional dict from the page's drop-downs, e.g. {'occasion': 'formal'}. '' clears a preference.
    """
    t = re.sub(r'\s+', ' ', text.lower()).strip()

    if RESET_RX.search(t):
        ctx.clear()
        return dict(examples_reply('Okay, we are starting fresh. Tell me a garment and its colour, like "maroon shirt".'), type='info')

    for k, v in (prefs or {}).items():                       # drop-down choices from the page
        if v is not None and k in ('occasion', 'season', 'gender'): setattr(ctx, k, v)
    pref_mentioned = detect_prefs(t, ctx)                   # words in the message win over drop-downs

    pairs = find_pairs(t)
    anchor = next((p for p in pairs if p.kind in PARTNER), None)          # a top / bottom / dress with a colour
    slot_pairs = [p for p in pairs if p.kind in ('footwear', 'accessories')]
    m = COLOUR_RX.search(t)
    colour = ALIAS.get(m.group(1), m.group(1)) if m else ''
    item = ITEM_RX.search(t)
    cue = FOLLOW_RX.search(t)
    explain, more = bool(EXPLAIN_RX.search(t)), bool(MORE_RX.search(t))
    if more and ctx.has_piece:                               # 'another option' drops manual swaps and flips to the 2nd choice
        ctx.over, ctx.last_change, ctx.alt = {}, '', not ctx.alt

    # husband / wife: coordinate with the user's piece, and keep follow-ups ("what about winter?") on that person
    who = COMPANION_RX.search(t)
    asked = bool(who and MATCH_RX.search(t))
    if asked and anchor: ctx.set_piece(anchor.colour, anchor.word, anchor.kind)
    if ctx.has_piece and (asked or (ctx.companion and not pairs and not item and (pref_mentioned or more))):
        if asked: ctx.companion = 'wife' if who.group(1) == 'wife' else 'husband'
        return companion_reply(ctx)
    # an event with no garment or colour named: do not restyle an unrelated earlier piece
    event = EVENT_RX.search(t)
    if event and ASK_WEAR_RX.search(t) and not colour and not item:
        return dict(examples_reply(f'For a {event.group(1)}, rich or soft festive shades such as emerald, maroon, peach or ivory with a little gold work well. '
                                   'Tell me the piece and colour you have in mind and I will build the outfit around it.'), type='info')
    # (a) the user swaps ONE part of the current outfit: "what about beige pants instead?"
    if anchor and ctx.has_piece and cue and {anchor.kind, ctx.kind} == {'top', 'bottom'}:
        ctx.swap('partner', anchor.colour)
        return build_recommendation(ctx)
    # (b) the user describes a new piece: "navy shirt" (maybe with "brown shoes" or other half of the outfit)
    if anchor:
        ctx.set_piece(anchor.colour, anchor.word, anchor.kind)
        for p in pairs:
            if p.kind in ('footwear', 'accessories'): ctx.swap(p.kind, p.colour)
            elif p is not anchor and p.kind in PARTNER and p.kind != anchor.kind and anchor.kind != 'dress':
                ctx.swap('partner', p.colour)
        return build_recommendation(ctx)
    # (c) colour for shoes/accessories only: "brown shoes instead?"
    if slot_pairs and ctx.has_piece:
        for p in slot_pairs: ctx.swap(p.kind, p.colour)
        return build_recommendation(ctx)
    if slot_pairs:
        return examples_reply(f'Nice, {slot_pairs[0].colour} {slot_pairs[0].word}! Which garment are you wearing with them? Tell me its colour too, like "navy shirt".')
    # (d) only a colour: "what about navy?" (keeps the earlier garment) or an answer to "what colour is it?"
    # a bare colour only counts in a short message or a fashion-related one (so "why is the sky blue" is not an outfit)
    asks_general_question = re.match(r"(who|why|when|where|which|how|what is|what are|what's)\b", t)
    short = len(t.split()) <= (6 if ctx.has_piece or ctx.pending_item else 4)
    if colour and (TOPIC_RX.search(t) or cue or (short and not asks_general_question)):
        if ctx.has_piece: ctx.set_piece(colour, ctx.item, ctx.kind)
        elif ctx.pending_item: ctx.set_piece(colour, ctx.pending_item, ctx.pending_kind)
        else:
            ctx.set_piece(colour, 'piece', 'top')
            return build_recommendation(ctx, assumed=True)
        return build_recommendation(ctx)
    # (e) only a garment: "I have a shirt" -> ask for the colour
    if item and KIND_OF[item.group(1)] in PARTNER:
        ctx.pending_item, ctx.pending_kind = item.group(1), KIND_OF[item.group(1)]
        names = ', '.join(list(C)[:6])
        return examples_reply(f'Nice choice. What colour is the {item.group(1)}? I know colours like {names}.',
                              ['Navy', 'Maroon', 'Olive', 'Black'])
    # (f) follow-ups that need no new colour: "make it formal", "why does this work?", "another option"
    if ctx.has_piece and (pref_mentioned or explain or more or item or TOPIC_RX.search(t)):
        return build_recommendation(ctx, explain=explain and not (pref_mentioned or more))
    # (g) small talk and help
    if GREET_RX.search(t) or THANKS_RX.search(t) or HELP_RX.search(t):
        if GREET_RX.search(t): msg = 'Hello! I am Colour Match. Tell me a garment and its colour and I will suggest matching bottoms, shoes and accessories.'
        elif HELP_RX.search(t): msg = 'I suggest bottoms, shoes and accessories for a garment you own, explain the colour match, and adjust it for casual, formal or party looks in summer or winter. Try "navy shirt".'
        else: msg = 'You are welcome! Describe another garment or change something, like "make it formal".'
        return dict(examples_reply(msg), type='info')
    if pref_mentioned or TOPIC_RX.search(t) or item:
        return examples_reply('Tell me one garment and its colour, like "maroon shirt", and I will build the outfit.')
    return dict(examples_reply('I only help with outfits and colour matching. Try a garment and its colour, like "navy blazer".'), type='info')
