import pytest

from stages.chunk_analyzer.hyphenated_words import join_hyphenated_words

# Token lists copied from the real output of spaCy fr_core_news_sm.


@pytest.mark.parametrize(
    "text, tagged, expected",
    [
        (
            "Excusez-moi,",
            [("Excusez", "PROPN"), ("-moi", "PRON"), (",", "PUNCT")],
            [("Excusez-moi", "PROPN")],
        ),
        (
            "où puis-je trouver",
            [("où", "PRON"), ("puis", "CCONJ"), ("-je", "PRON"), ("trouver", "VERB")],
            [("où", "PRON"), ("puis-je", "CCONJ"), ("trouver", "VERB")],
        ),
        (
            "Y a-t-il un bus ?",
            [("Y", "PRON"), ("a", "AUX"), ("-t", "PRON"), ("-il", "PRON"), ("un", "DET"),
             ("bus", "NOUN"), ("?", "PUNCT")],
            [("Y", "PRON"), ("a-t-il", "AUX"), ("un", "DET"), ("bus", "NOUN")],
        ),
        # the hyphen as a token of its own, tagged as a word
        ("Allez-y !", [("Allez", "NOUN"), ("-", "NOUN"), ("y", "PRON"), ("!", "PUNCT")], [("Allez-y", "NOUN")]),
        # ... or tagged as punctuation
        ("vingt-deux", [("vingt", "NUM"), ("-", "PUNCT"), ("deux", "NUM")], [("vingt-deux", "NUM")]),
        ("Va-t'en !", [("Va", "VERB"), ("-", "PROPN"), ("t'", "NOUN"), ("en", "ADP"), ("!", "PUNCT")], [("Va-t'en", "VERB")]),
        # already whole
        ("Est-il là", [("Est-il", "VERB"), ("là", "ADV")], [("Est-il", "VERB"), ("là", "ADV")]),
    ],
)
def test_pieces_of_a_hyphenated_word_are_joined(text, tagged, expected):
    assert join_hyphenated_words(text, tagged) == expected


def test_elided_word_before_a_hyphenated_one_stays_apart():
    # "Qu'" is a separate word: unit assembly makes the elision group
    tagged = [("Qu'", "PRON"), ("est", "AUX"), ("-ce", "PRON")]
    assert join_hyphenated_words("Qu'est-ce", tagged) == [("Qu'", "PRON"), ("est-ce", "AUX")]


def test_spaced_dash_joins_nothing():
    tagged = [("Paris", "PROPN"), ("-", "PUNCT"), ("Lyon", "PROPN")]
    assert join_hyphenated_words("Paris - Lyon", tagged) == [("Paris", "PROPN"), ("Lyon", "PROPN")]
    # a word stuck to a dash loses the dash
    tagged = [("Paris", "PROPN"), ("-Lyon", "PROPN")]
    assert join_hyphenated_words("Paris -Lyon", tagged) == [("Paris", "PROPN"), ("Lyon", "PROPN")]


def test_punctuation_after_a_dangling_hyphen_is_dropped():
    assert join_hyphenated_words("mot-, dit", [("mot", "NOUN"), ("-", "PUNCT"), (",", "PUNCT"), ("dit", "VERB")]) == [
        ("mot", "NOUN"), ("dit", "VERB")]


def test_non_breaking_hyphen_becomes_a_plain_one():
    assert join_hyphenated_words("dis\u2011moi", [("dis\u2011moi", "VERB")]) == [("dis-moi", "VERB")]


def test_only_punctuation_gives_no_word():
    assert join_hyphenated_words("... -", [("...", "PUNCT"), ("-", "NOUN")]) == []
