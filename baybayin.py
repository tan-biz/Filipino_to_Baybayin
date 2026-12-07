"""Filipino (Latin script) -> Baybayin (Unicode block U+1700-U+171F) transliterator.

Rules implemented:
  * Every consonant carries an inherent "a".
  * Kudlit above (U+1712) marks e/i, kudlit below (U+1713) marks o/u.
  * "ng" is a single character (NGA).
  * A consonant with no following vowel is a final consonant. It gets a virama
    (U+1714) or nothing at all, depending on `final_consonant`.
  * Standalone vowels use the three vowel letters (A, E/I, O/U).
  * d and r share one letter. Loan letters (c, q, f, v, z, j, x, ñ) are mapped
    to their closest Filipino sounds before conversion.
"""
from datetime import date
import random
import re

VOWELS = {
    "a": "\u1700",
    "e": "\u1701", "i": "\u1701",
    "o": "\u1702", "u": "\u1702",
}

CONSONANTS = {
    "k": "\u1703", "g": "\u1704", "ng": "\u1705",
    "t": "\u1706", "d": "\u1707", "r": "\u1707",
    "n": "\u1708", "p": "\u1709", "b": "\u170A",
    "m": "\u170B", "y": "\u170C", "l": "\u170E",
    "w": "\u170F", "s": "\u1710", "h": "\u1711",
}

KUDLIT = {
    "a": "",
    "e": "\u1712", "i": "\u1712",
    "o": "\u1713", "u": "\u1713",
}

VIRAMA = "\u1714"

# Words whose written form differs from how they are read.
# Extend this (later: load it from the database) as you find more cases.
EXCEPTIONS = {
    "mga": "manga",
    "ng": "nang",
}

_LOAN_LETTERS = str.maketrans({
    "c": "k", "q": "k", "f": "p", "v": "b", "z": "s",
    "j": "dy", "x": "ks",
})

_WORD = re.compile(r"[A-Za-zÑñ]+")

BAYBAYIN_VOWEL_CHART = (
    {"label": "A", "glyph": VOWELS["a"], "pronunciation": "ah (as in ama)"},
    {"label": "E / I", "glyph": VOWELS["i"], "pronunciation": "eh / ee (as in ibon)"},
    {"label": "O / U", "glyph": VOWELS["u"], "pronunciation": "oh / oo (as in umaga)"},
)

_CONSONANT_CHART_SPEC = (
    ("Ka", "k", "ka / ke-ki / ko-ku / k"),
    ("Ga", "g", "ga / ge-gi / go-gu / g"),
    ("Nga", "ng", "nga / nge-ngi / ngo-ngu / ng"),
    ("Ta", "t", "ta / te-ti / to-tu / t"),
    ("Da / Ra", "d", "da-ra / de-di-re-ri / do-du-ro-ru / d-r"),
    ("Na", "n", "na / ne-ni / no-nu / n"),
    ("Pa", "p", "pa / pe-pi / po-pu / p"),
    ("Ba", "b", "ba / be-bi / bo-bu / b"),
    ("Ma", "m", "ma / me-mi / mo-mu / m"),
    ("Ya", "y", "ya / ye-yi / yo-yu / y"),
    ("La", "l", "la / le-li / lo-lu / l"),
    ("Wa", "w", "wa / we-wi / wo-wu / w"),
    ("Sa", "s", "sa / se-si / so-su / s"),
    ("Ha", "h", "ha / he-hi / ho-hu / h"),
)

BAYBAYIN_CONSONANT_CHART = tuple(
    {
        "label": label,
        "a": CONSONANTS[key],
        "ei": CONSONANTS[key] + KUDLIT["i"],
        "ou": CONSONANTS[key] + KUDLIT["u"],
        "final": CONSONANTS[key] + VIRAMA,
        "pronunciation": pronunciation,
    }
    for label, key, pronunciation in _CONSONANT_CHART_SPEC
)


def _normalize(word: str) -> str:
    word = word.lower().replace("ñ", "niy")  # niño -> ni-ni-yo, no clusters
    word = re.sub(r"c(?=[ei])", "s", word)  # cebu -> sebu
    return word.translate(_LOAN_LETTERS)


def breakdown_word(word: str, final_consonant: str = "virama") -> list[tuple[str, str]]:
    """Split a word into (syllable, baybayin_glyph) pairs using the transliterator rules."""
    if final_consonant not in ("virama", "drop"):
        raise ValueError("final_consonant must be 'virama' or 'drop'")

    w = _normalize(EXCEPTIONS.get(word.lower(), word))
    parts: list[tuple[str, str]] = []
    i = 0
    while i < len(w):
        ch = "ng" if w.startswith("ng", i) else w[i]
        i += len(ch)

        if ch in VOWELS:                      # standalone vowel
            parts.append((ch, VOWELS[ch]))
        elif ch not in CONSONANTS:            # unknown character: keep as is
            parts.append((ch, ch))
        elif i < len(w) and w[i] in VOWELS:   # consonant + vowel
            parts.append((ch + w[i], CONSONANTS[ch] + KUDLIT[w[i]]))
            i += 1
        else:                                 # final consonant
            parts.append((ch, CONSONANTS[ch] + (VIRAMA if final_consonant == "virama" else "")))
    return parts


def transliterate_word(word: str, final_consonant: str = "virama") -> str:
    """Transliterate a single word into Baybayin."""
    return "".join(glyph for _, glyph in breakdown_word(word, final_consonant))


def breakdown_text(text: str, final_consonant: str = "virama") -> list[dict[str, object]]:
    """Return per-word syllable breakdowns for all words in `text`."""
    results: list[dict[str, object]] = []
    for match in _WORD.finditer(text):
        word = match.group()
        syllables = breakdown_word(word, final_consonant)
        results.append({
            "word": word,
            "baybayin": "".join(glyph for _, glyph in syllables),
            "syllables": syllables,
        })
    return results


_REV_VOWELS = {"\u1700": "a", "\u1701": "i", "\u1702": "u"}
_REV_CONSONANTS = {
    "\u1703": "k", "\u1704": "g", "\u1705": "ng",
    "\u1706": "t", "\u1707": "d", "\u1708": "n",
    "\u1709": "p", "\u170A": "b", "\u170B": "m",
    "\u170C": "y", "\u170E": "l", "\u170F": "w",
    "\u1710": "s", "\u1711": "h",
}


def from_baybayin(text: str) -> str:
    """Convert Baybayin Unicode text back into readable Latin syllables."""
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in _REV_VOWELS:
            out.append(_REV_VOWELS[ch])
            i += 1
        elif ch in _REV_CONSONANTS:
            base = _REV_CONSONANTS[ch]
            nxt = text[i + 1] if i + 1 < len(text) else ""
            if nxt == "\u1712":
                out.append(base + "i")
                i += 2
            elif nxt == "\u1713":
                out.append(base + "u")
                i += 2
            elif nxt == VIRAMA:
                out.append(base)
                i += 2
            else:
                out.append(base + "a")
                i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


WORD_OF_THE_DAY = (
    ("mabuhay", "Long live / welcome"),
    ("kalayaan", "Freedom / liberty"),
    ("bayanihan", "Community spirit and cooperation"),
    ("pagmamahal", "Love and care"),
    ("kapayapaan", "Peace and tranquility"),
    ("karunungan", "Wisdom and knowledge"),
    ("tahanan", "Home / dwelling"),
    ("kaibigan", "Friend"),
    ("salamat", "Thank you"),
    ("liwanag", "Light / clarity"),
    ("diwa", "Spirit / essence"),
    ("lakas", "Strength"),
)


def get_word_of_the_day(
    day_index: int | None = None,
    custom_words: list[dict[str, object]] | None = None,
) -> dict[str, str]:
    """Return today's featured Filipino word, its Baybayin form, and meaning."""
    pool: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in custom_words or []:
        word_val = str(item.get("word") or "").strip()
        meaning_val = str(item.get("meaning") or "").strip()
        key = word_val.casefold()
        if word_val and key not in seen:
            seen.add(key)
            pool.append((word_val, meaning_val))
    for word_val, meaning_val in WORD_OF_THE_DAY:
        key = word_val.casefold()
        if key not in seen:
            seen.add(key)
            pool.append((word_val, meaning_val))

    idx = (date.today().toordinal() if day_index is None else day_index) % len(pool)
    word, meaning = pool[idx]
    return {
        "word": word,
        "baybayin": to_baybayin(word, "virama"),
        "meaning": meaning,
    }


def generate_quiz_question(rng: random.Random | None = None) -> dict[str, object]:
    """Generate a 4-choice Baybayin practice question with explanation."""
    rand = rng or random.Random()
    if rand.random() < 0.65:
        pool: list[tuple[str, str, str]] = [
            (item["glyph"], item["label"].lower(), f"{item['glyph']} is the standalone vowel '{item['label']}' ({item['pronunciation']}).")
            for item in BAYBAYIN_VOWEL_CHART
        ]
        for row in BAYBAYIN_CONSONANT_CHART:
            base = row["label"].split("/")[0].strip().lower()
            stem = base[:-1]
            pool.append((row["a"], base, f"{row['a']} has no kudlit, so it reads as '{base}'."))
            pool.append((row["ei"], f"{stem}e / {stem}i", f"{row['ei']} has a kudlit above, changing the vowel to e/i."))
            pool.append((row["ou"], f"{stem}o / {stem}u", f"{row['ou']} has a kudlit below, changing the vowel to o/u."))
            pool.append((row["final"], f"{stem} (final)", f"{row['final']} has a virama (+), canceling the inherent 'a'."))
        glyph, answer, explanation = rand.choice(pool)
        distractors = rand.sample(sorted({ans for _, ans, _ in pool if ans != answer}), 3)
        options = [answer, *distractors]
        rand.shuffle(options)
        return {
            "prompt": f"How do you read the Baybayin character {glyph}?",
            "glyph": glyph,
            "options": options,
            "answer": answer,
            "explanation": explanation,
        }

    word, meaning = rand.choice(WORD_OF_THE_DAY)
    answer = to_baybayin(word, "virama")
    other_words = [w for w, _ in WORD_OF_THE_DAY if w != word]
    distractors = [to_baybayin(w, "virama") for w in rand.sample(other_words, 3)]
    options = [answer, *distractors]
    rand.shuffle(options)
    return {
        "prompt": f"Which Baybayin matches '{word}' ({meaning})?",
        "glyph": word,
        "options": options,
        "answer": answer,
        "explanation": f"'{word}' transliterates to {answer}.",
    }


def to_baybayin(text: str, final_consonant: str = "virama") -> str:
    """Transliterate a whole string. Spaces, digits and punctuation pass through."""
    return _WORD.sub(lambda m: transliterate_word(m.group(), final_consonant), text)


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        print(to_baybayin(" ".join(sys.argv[1:])))
    else:
        print("Type Filipino text (Ctrl+C to quit):")
        while True:
            try:
                print(to_baybayin(input("> ")))
            except (KeyboardInterrupt, EOFError):
                break
