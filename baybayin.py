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


def _normalize(word: str) -> str:
    word = word.lower().replace("ñ", "niy")  # niño -> ni-ni-yo, no clusters
    word = re.sub(r"c(?=[ei])", "s", word)  # cebu -> sebu
    return word.translate(_LOAN_LETTERS)


def transliterate_word(word: str, final_consonant: str = "virama") -> str:
    if final_consonant not in ("virama", "drop"):
        raise ValueError("final_consonant must be 'virama' or 'drop'")

    w = _normalize(EXCEPTIONS.get(word.lower(), word))
    out = []
    i = 0
    while i < len(w):
        ch = "ng" if w.startswith("ng", i) else w[i]
        i += len(ch)

        if ch in VOWELS:                      # standalone vowel
            out.append(VOWELS[ch])
        elif ch not in CONSONANTS:            # unknown character: keep as is
            out.append(ch)
        elif i < len(w) and w[i] in VOWELS:   # consonant + vowel
            out.append(CONSONANTS[ch] + KUDLIT[w[i]])
            i += 1
        else:                                 # final consonant
            out.append(CONSONANTS[ch] + (VIRAMA if final_consonant == "virama" else ""))
    return "".join(out)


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
