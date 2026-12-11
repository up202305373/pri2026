"""Direction-of-comparison ranking.

Motivation: dense embeddings place "the original is better" and "the sequel
is better" very close together, so S3-style queries retrieve comparisons with
the *wrong polarity*. This module extracts which side of an original/sequel
comparison a text favours ("old" or "new") and uses it to re-weight scores.

The same rule is applied to the query and to every retrieved review, for every
query. It triggers on query *content* (an old/new entity plus a polarity word),
never on query ids. Queries without such a pair are left untouched, so S1 and
S2 are unaffected. Parameters are fixed here and must not be tuned on the
judgements.

Stance rules (per sentence, one pass over the tokens):
  * entity words:    old = original, predecessor, "first game"...
                     new = sequel, successor, newer, latest...
  * polarity words:  better/best/... (+1), worse/inferior/... (-1),
                     downgrade/regression (-1, relational: the entity named
                     is the reference point, e.g. "downgrade from the original")
  * a polarity word only attaches to an entity if no other polarity word lies
    between them ("disappointing downgrade of the first game": the entity
    belongs to "downgrade")
  * a negation in the 3 tokens before a polarity word flips its sign
  * subject mode ("the original is better"): polarity applies to the entity.
    object mode ("better than the original", "downgrade from the original"):
    the entity is the reference, so the stance is the opposite one for +1 and
    the entity itself for -1.
"""

import re

WINDOW = 5            # max token distance between a polarity word and an entity
NEGATION_LOOKBACK = 3
DIRECTION_BONUS = 0.20
DIRECTION_PENALTY = 0.20

OLD = "old"
NEW = "new"
OPPOSITE = {OLD: NEW, NEW: OLD}

OLD_TERMS = {"original", "originals", "predecessor", "previous", "older", "prior"}
NEW_TERMS = {"sequel", "sequels", "successor", "newer", "latest", "followup"}
FIRST_NOUNS = {"game", "one", "entry", "part", "installment", "title", "version"}

POSITIVE = {"better", "best", "superior", "improved", "improvement", "prefer",
            "preferred", "stronger", "greater", "beats", "outperforms"}
NEGATIVE = {"worse", "worst", "inferior", "weaker", "disappointing",
            "disappointed", "ruined", "lackluster"}
RELATIONAL_NEGATIVE = {"downgrade", "downgraded", "regression", "regressed"}

OBJECT_MARKERS = {"than", "as", "from", "to", "over"}
NEGATIONS = {
    "not", "no", "never", "without", "cannot", "cant", "wont", "doesnt", "dont",
    "didnt", "isnt", "arent", "wasnt", "werent", "couldnt", "wouldnt",
    "shouldnt", "hasnt", "havent", "hardly", "barely",
}

_TOKEN = re.compile(r"[A-Za-z0-9']+|[.!?;\n]")


def _sentences(text):
    """Yield lists of normalised tokens, one list per sentence/clause."""
    sentence = []
    for raw in _TOKEN.findall(text or ""):
        if not raw[0].isalnum():
            if sentence:
                yield sentence
            sentence = []
            continue
        sentence.append(raw.lower().replace("'", ""))
    if sentence:
        yield sentence


def _entities(tokens):
    """Return {token_index: OLD|NEW} for every entity mention."""
    found = {}
    for i, tok in enumerate(tokens):
        if tok in OLD_TERMS:
            found[i] = OLD
        elif tok in NEW_TERMS:
            found[i] = NEW
        elif tok == "first" and i + 1 < len(tokens) and tokens[i + 1] in FIRST_NOUNS:
            found[i] = OLD
    return found


def _polarities(tokens):
    """Return [(index, sign, relational)] for every polarity word."""
    found = []
    for i, tok in enumerate(tokens):
        if tok in POSITIVE:
            sign, relational = 1, False
        elif tok in NEGATIVE:
            sign, relational = -1, False
        elif tok in RELATIONAL_NEGATIVE:
            sign, relational = -1, True
        else:
            continue
        if any(t in NEGATIONS for t in tokens[max(0, i - NEGATION_LOOKBACK):i]):
            sign = -sign
        found.append((i, sign, relational))
    return found


def stance_counts(text):
    """Count how often `text` favours the old and the new game."""
    counts = {OLD: 0, NEW: 0}
    for tokens in _sentences(text):
        entities = _entities(tokens)
        if not entities:
            continue
        polarities = _polarities(tokens)
        polarity_positions = [p[0] for p in polarities]
        for p_idx, sign, relational in polarities:
            for e_idx, entity in entities.items():
                if abs(e_idx - p_idx) > WINDOW:
                    continue
                lo, hi = sorted((p_idx, e_idx))
                if any(lo < q < hi for q in polarity_positions):
                    continue  # a nearer polarity word owns this entity
                if p_idx < e_idx:
                    between = tokens[p_idx + 1:e_idx]
                else:
                    between = tokens[max(0, e_idx - 2):e_idx]
                object_mode = relational or any(t in OBJECT_MARKERS for t in between)
                if object_mode:
                    favoured = OPPOSITE[entity] if sign > 0 else entity
                else:
                    favoured = entity if sign > 0 else OPPOSITE[entity]
                counts[favoured] += 1
    return counts


def stance(text):
    """Return OLD, NEW or None (no evidence, or evidence for both sides)."""
    counts = stance_counts(text)
    if counts[OLD] > counts[NEW]:
        return OLD
    if counts[NEW] > counts[OLD]:
        return NEW
    return None


def direction_score(score, review_text, query_stance):
    """Boost reviews whose stance matches the query, penalise opposite ones."""
    if query_stance is None:
        return score
    review_stance = stance(review_text)
    if review_stance is None:
        return score
    if review_stance == query_stance:
        return score * (1 + DIRECTION_BONUS)
    return score * (1 - DIRECTION_PENALTY)
