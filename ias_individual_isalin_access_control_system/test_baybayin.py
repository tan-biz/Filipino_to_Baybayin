import pytest

from baybayin import to_baybayin, transliterate_word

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
