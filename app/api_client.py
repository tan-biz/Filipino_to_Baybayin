"""External Dictionary and Text-to-Speech API helpers for ISALIN."""

from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import quote_plus

import httpx

_TAG_RE = re.compile(r"<[^>]+>")
_USER_AGENT = "ISALIN-Baybayin/1.0 (https://github.com/tan-biz/Filipino_to_Baybayin)"


def _clean_html(raw: str) -> str:
    """Strip HTML tags and decode entities from dictionary API snippets."""
    text = _TAG_RE.sub("", raw or "")
    return " ".join(html.unescape(text).split())


def lookup_word(word: str, client: httpx.Client | None = None) -> dict[str, Any]:
    """Fetch Tagalog or English definitions and examples for `word`."""
    clean = (word or "").strip().strip(".,!?;:\"'()[]{}")
    if not clean:
        raise ValueError("Enter or select a word to look up.")

    encoded = quote_plus(clean.lower())
    own_client = client is None
    http = client or httpx.Client(timeout=8.0, follow_redirects=True, headers={"User-Agent": _USER_AGENT})
    try:
        # 1. Try Wiktionary REST API (supports Tagalog 'tl' and English 'en')
        wiki_resp = http.get(f"https://en.wiktionary.org/api/rest_v1/page/definition/{encoded}")
        if wiki_resp.status_code == 200:
            payload = wiki_resp.json()
            for lang_key, lang_label in (("tl", "Tagalog"), ("en", "English")):
                sections = payload.get(lang_key)
                if not sections:
                    continue
                entries = []
                for section in sections[:3]:
                    pos = section.get("partOfSpeech", "Term")
                    defs = []
                    examples = []
                    for item in section.get("definitions", [])[:3]:
                        d_text = _clean_html(item.get("definition", ""))
                        if d_text:
                            defs.append(d_text)
                        for ex in item.get("examples", [])[:2]:
                            ex_text = _clean_html(ex)
                            if ex_text:
                                examples.append(ex_text)
                    if defs:
                        entries.append({
                            "part_of_speech": pos,
                            "definitions": defs,
                            "examples": examples,
                        })
                if entries:
                    return {
                        "word": clean,
                        "language": lang_label,
                        "entries": entries,
                        "source": "Wiktionary",
                    }

        # 2. Fallback to Free Dictionary API (English)
        dict_resp = http.get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{encoded}")
        if dict_resp.status_code == 200:
            data = dict_resp.json()
            if isinstance(data, list) and data:
                entries = []
                for meaning in data[0].get("meanings", [])[:3]:
                    pos = meaning.get("partOfSpeech", "Term")
                    defs = []
                    examples = []
                    for item in meaning.get("definitions", [])[:3]:
                        d_text = (item.get("definition") or "").strip()
                        if d_text:
                            defs.append(d_text)
                        ex_text = (item.get("example") or "").strip()
                        if ex_text:
                            examples.append(ex_text)
                    if defs:
                        entries.append({
                            "part_of_speech": pos,
                            "definitions": defs,
                            "examples": examples,
                        })
                if entries:
                    return {
                        "word": clean,
                        "language": "English",
                        "entries": entries,
                        "source": "Free Dictionary API",
                    }
    finally:
        if own_client:
            http.close()

    raise LookupError(f"No dictionary definition found for '{clean}'.")


def build_tts_url(text: str, lang: str = "tl") -> str:
    """Build a Tagalog/Filipino Text-to-Speech API URL for `text`."""
    clean = " ".join((text or "").split())[:200]
    if not clean:
        raise ValueError("Enter some text to pronounce.")
    return f"https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl={quote_plus(lang)}&q={quote_plus(clean)}"


def fetch_tts_audio(text: str, lang: str = "tl", client: httpx.Client | None = None) -> bytes:
    """Download pronunciation audio bytes from the TTS API."""
    url = build_tts_url(text, lang=lang)
    own_client = client is None
    http = client or httpx.Client(timeout=8.0, follow_redirects=True, headers={"User-Agent": _USER_AGENT})
    try:
        resp = http.get(url)
        resp.raise_for_status()
        return resp.content
    finally:
        if own_client:
            http.close()
