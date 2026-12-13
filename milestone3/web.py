"""HTML rendering for the Milestone 3 search UI.

Kept separate from ``app.py`` so the HTTP server and the presentation layer can
be changed independently. All values coming from Solr are escaped here.
"""

import html
import os
import re
from string import Template

BASE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(BASE, "templates", "index.html")
SNIPPET_CHARS = 500

_WORD = re.compile(r"[A-Za-z0-9']+")

def _plain(value):
    """Turn a Solr field (string or list) into one plain, unescaped line."""
    if isinstance(value, list):
        value = ", ".join(str(item) for item in value)
    return str(value or "")

def _text(value):
    """Render a Solr field (string or list) as one escaped line."""
    return html.escape(_plain(value))


def _review_metadata(doc):
    items = []
    for key, label in (("user", "User"), ("post_date", "Date")):
        value = doc.get(key)
        text = _plain(value).strip() if value is not None else ""
        if text:
            items.append(f"<span>{label}: {html.escape(text)}</span>")

    playtime = doc.get("playtime")
    if playtime is not None and playtime != "":
        if isinstance(playtime, (int, float)):
            text = f"{playtime:g}"
        else:
            text = _plain(playtime).strip()
        if text:
            items.append(f'<span>Playtime: {html.escape(text)} min</span>')

    return "".join(items)


def _highlight(text, query):
    """Escape ``text`` and wrap query words in <mark>."""
    tokens = sorted(
        {token for token in _WORD.findall(query.lower()) if len(token) > 1},
        key=len,
        reverse=True,
    )
    if not tokens:
        return html.escape(text)

    pattern = re.compile(
        "(" + "|".join(re.escape(token) for token in tokens) + ")",
        re.IGNORECASE,
    )
    pieces = []
    last = 0
    for match in pattern.finditer(text):
        pieces.append(html.escape(text[last:match.start()]))
        pieces.append(f"<mark>{html.escape(match.group(0))}</mark>")
        last = match.end()
    pieces.append(html.escape(text[last:]))
    return "".join(pieces)


def _setup_pills(infos, current):
    items = []
    for name, label, hint in infos:
        checked = " checked" if name == current else ""
        items.append(
            '<label class="setup">'
            f'<input type="radio" name="setup" value="{html.escape(name)}"{checked} form="search-form">'
            '<span class="setup-body">'
            f'<span class="setup-label">{html.escape(label)}</span>'
            f'<span class="setup-hint">{html.escape(hint)}</span>'
            "</span></label>"
        )
    return "".join(items)


def _chunk_grouping_pills(infos, current, enabled):
    if not enabled:
        return (
            '<input type="hidden" name="chunk_grouping" '
            f'value="{html.escape(current)}" form="search-form">'
        )

    items = []
    for name, hint in infos:
        checked = " checked" if name == current else ""
        items.append(
            '<label class="setup">'
            f'<input type="radio" name="chunk_grouping" '
            f'value="{html.escape(name)}"{checked} form="search-form">'
            '<span class="setup-body">'
            f'<span class="setup-label">{html.escape(name.title())}</span>'
            f'<span class="setup-hint">{html.escape(hint)}</span>'
            "</span></label>"
        )
    return "".join(items)


def page(query, infos, setup, chunk_grouping_infos, chunk_grouping,
         chunk_grouping_enabled, body):
    """Render the full document around an already-built results body."""
    with open(TEMPLATE, encoding="utf-8") as handle:
        template = Template(handle.read())

    title = f"{query} · Game Review Search Engine" if query else "Game Review Search Engine"
    return template.substitute(
        title=html.escape(title),
        q=html.escape(query),
        setup_pills=_setup_pills(infos, setup),
        chunk_grouping_pills=_chunk_grouping_pills(
            chunk_grouping_infos, chunk_grouping, chunk_grouping_enabled
        ),
        body=body,
    )


_CHEVRON = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
    'aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg>'
)


def results(docs, query, setup, chunk_grouping, elapsed_ms):
    cards = []
    for rank, doc in enumerate(docs, start=1):
        full = " ".join(_plain(doc.get("review")).split())
        truncated = len(full) > SNIPPET_CHARS
        snippet = full[:SNIPPET_CHARS].rstrip() + "…" if truncated else full

        game = _text(doc.get("name")) or "Unknown game"
        metadata_html = _review_metadata(doc)
        docid = _text(doc.get("review_id", doc.get("id")))

        if truncated:
            full_id = f"review-{rank}"
            review_html = (
                f'<p class="review review-snippet">{_highlight(snippet, query)}</p>'
                f'<div class="review-full" id="{full_id}" hidden>'
                f'<p class="review">{_highlight(full, query)}</p>'
                "</div>"
            )
            toggle_html = (
                '<button class="expand" type="button" '
                f'aria-expanded="false" aria-controls="{full_id}">'
                "<span>Show full review</span>"
                f"{_CHEVRON}</button>"
            )
            card_class = "result has-more"
        else:
            review_html = f'<p class="review">{_highlight(full, query)}</p>'
            toggle_html = ""
            card_class = "result"

        cards.append(
            f'<article class="{card_class}" style="--i:{min(rank - 1, 10)}">'
            f'<div class="rank" aria-hidden="true">{rank}</div>'
            '<div class="content">'
            '<div class="result-head">'
            '<div class="result-title">'
            f'<h2 class="game">Game: {game}</h2>'
            f'<div class="review-meta">{metadata_html}</div>'
            '</div>'
            f'<span class="score" title="Retrieval score">{doc.get("score", 0):.4f}</span>'
            "</div>"
            f"{review_html}"
            f'<div class="result-foot"><code>{docid}</code>{toggle_html}</div>'
            "</div></article>"
        )

    grouping_html = ""
    if chunk_grouping is not None:
        grouping_html = (
            '<span class="sep" aria-hidden="true">·</span>'
            f'<span>chunk grouping <strong>{_text(chunk_grouping)}</strong></span>'
        )

    return (
        '<div class="result-bar">'
        f'<span><strong>{len(docs)}</strong> reviews</span>'
        '<span class="sep" aria-hidden="true">·</span>'
        f'<span>setup <strong>{_text(setup)}</strong></span>'
        f"{grouping_html}"
        '<span class="sep" aria-hidden="true">·</span>'
        f"<span>{elapsed_ms:.0f} ms</span>"
        "</div>"
        '<div class="results">' + "".join(cards) + "</div>"
    )


def empty_state():
    return (
        '<section class="empty">'
        '<div class="empty-icon" aria-hidden="true">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="11" cy="11" r="7"></circle>'
        '<path d="m20 20-3.5-3.5"></path>'
        "</svg></div>"
        "<h2>Search the review corpus</h2>"
        "<p>Type a technical issue, aspect opinion, or comparison to get started.</p>"
        "</section>"
    )


def no_results(query):
    return (
        '<section class="empty">'
        '<div class="empty-icon" aria-hidden="true">∅</div>'
        "<h2>No reviews found</h2>"
        f"<p>Nothing matched <strong>{_text(query)}</strong>. Try broader wording.</p>"
        "</section>"
    )


def error(message):
    return (
        '<section class="alert" role="alert">'
        "<h2>Search failed</h2>"
        f"<p>{_text(message)}</p>"
        '<p class="alert-hint">Check that the Solr container is running on '
        "<code>localhost:8983</code>.</p>"
        "</section>"
    )
