import pytest

from baybayin import (
    BAYBAYIN_CONSONANT_CHART,
    BAYBAYIN_VOWEL_CHART,
    breakdown_text,
    breakdown_word,
    from_baybayin,
    generate_quiz_question,
    get_word_of_the_day,
    to_baybayin,
    transliterate_word,
)

# Baybayin code points, for readable expectations
A, I, U = "\u1700", "\u1701", "\u1702"
KA, GA, NGA, TA, DA, NA = "\u1703", "\u1704", "\u1705", "\u1706", "\u1707", "\u1708"
PA, BA, MA, YA, LA, WA, SA, HA = (
    "\u1709", "\u170A", "\u170B", "\u170C", "\u170E", "\u170F", "\u1710", "\u1711",
)
KUD_I, KUD_U, VIRAMA = "\u1712", "\u1713", "\u1714"


@pytest.mark.parametrize("word, expected", [
    ("bata",     BA + TA),
    ("aso",      A + SA + KUD_U),
    ("tao",      TA + U),
    ("kuya",     KA + KUD_U + YA),
    ("kolehiyo", KA + KUD_U + LA + KUD_I + HA + KUD_I + YA + KUD_U),
    ("ibon",     I + BA + KUD_U + NA + VIRAMA),
    ("ako",      A + KA + KUD_U),
])
def test_basic_words(word, expected):
    assert transliterate_word(word) == expected


def test_ng_is_single_character():
    assert transliterate_word("ngayon") == NGA + YA + KUD_U + NA + VIRAMA


def test_ng_followed_by_g():
    # sang-gol: final ng, then GA
    assert transliterate_word("sanggol") == SA + NGA + VIRAMA + GA + KUD_U + LA + VIRAMA


def test_final_consonant_virama():
    assert transliterate_word("bahay") == BA + HA + YA + VIRAMA


def test_final_consonant_drop():
    assert transliterate_word("bahay", final_consonant="drop") == BA + HA + YA


def test_standalone_ang():
    assert transliterate_word("ang") == A + NGA + VIRAMA


def test_d_and_r_share_letter():
    assert transliterate_word("dito") == transliterate_word("rito")
    assert transliterate_word("ra") == DA


def test_exception_mga_is_read_manga():
    assert transliterate_word("mga") == MA + NGA


def test_exception_ng_particle_is_read_nang():
    assert transliterate_word("ng") == NA + NGA + VIRAMA


def test_loan_letters():
    assert transliterate_word("cebu") == SA + KUD_I + BA + KUD_U   # c before e -> s
    assert transliterate_word("kape") == KA + PA + KUD_I
    assert transliterate_word("fe") == PA + KUD_I                   # f -> p
    assert transliterate_word("niño") == NA + KUD_I + NA + KUD_I + YA + KUD_U


def test_case_insensitive():
    assert to_baybayin("BATA") == to_baybayin("bata")
    assert to_baybayin("Bata") == to_baybayin("bata")


def test_sentence_keeps_spaces_and_punctuation():
    assert to_baybayin("ako ay bata!") == (
        A + KA + KUD_U + " " + A + YA + VIRAMA + " " + BA + TA + "!"
    )


def test_digits_pass_through():
    assert to_baybayin("bata 2") == BA + TA + " 2"


def test_empty_string():
    assert to_baybayin("") == ""


def test_invalid_option_raises():
    with pytest.raises(ValueError):
        to_baybayin("bata", final_consonant="nope")


def test_breakdown_word_and_text():
    assert breakdown_word("bata") == [("ba", BA), ("ta", TA)]
    assert breakdown_word("bahay") == [("ba", BA), ("ha", HA), ("y", YA + VIRAMA)]
    assert breakdown_word("bahay", final_consonant="drop") == [("ba", BA), ("ha", HA), ("y", YA)]

    words = breakdown_text("ako ay bata!")
    assert [w["word"] for w in words] == ["ako", "ay", "bata"]
    assert words[0]["syllables"] == [("a", A), ("ko", KA + KUD_U)]
    assert words[1]["baybayin"] == A + YA + VIRAMA


def test_baybayin_chart_data():
    assert len(BAYBAYIN_VOWEL_CHART) == 3
    assert len(BAYBAYIN_CONSONANT_CHART) == 14
    ka_row = next(row for row in BAYBAYIN_CONSONANT_CHART if row["label"] == "Ka")
    assert ka_row["a"] == KA
    assert ka_row["ei"] == KA + KUD_I
    assert ka_row["ou"] == KA + KUD_U
    assert ka_row["final"] == KA + VIRAMA


def test_from_baybayin_and_learning_helpers():
    import random

    assert from_baybayin(to_baybayin("mabuhay ako")) == "mabuhay aku"
    assert from_baybayin(BA + HA + YA + VIRAMA) == "bahay"

    wotd = get_word_of_the_day(day_index=0)
    assert wotd["word"] == "mabuhay"
    assert wotd["baybayin"] == to_baybayin("mabuhay")

    q = generate_quiz_question(random.Random(42))
    assert len(q["options"]) == 4
    assert q["answer"] in q["options"]
