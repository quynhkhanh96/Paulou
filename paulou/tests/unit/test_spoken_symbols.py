"""`normalize_for_speech`: dates, amounts, symbols and emoji (Decision Log D85)."""

import pytest

from stages.parsing.text_normalization import normalize_for_speech

CASES = [
    ("Bonjour 😊", "Bonjour"),
    ("Coucou 👩🏽‍💻 !", "Coucou !"),
    ("• un café → merci", "un café merci"),
    ("😊", ""),
    ("Le 15/03/2026.", "Le quinze mars deux mille vingt-six."),
    ("Le 01/04/2026", "Le premier avril deux mille vingt-six"),
    ("Le 15/03/26", "Le quinze mars vingt-six"),
    ("Le 15/03", "Le quinze trois"),
    ("Ça coûte 5€.", "Ça coûte cinq euros."),
    ("Ça coûte 5 €", "Ça coûte cinq euros"),
    ("Ça coûte 1 €", "Ça coûte un euro"),
    ("Ça coûte 12,50 €", "Ça coûte douze euros cinquante"),
    ("Ça coûte 2,5 €", "Ça coûte deux euros cinquante"),
    ("Ça coûte 2,05 €", "Ça coûte deux euros cinq"),
    ("Ça coûte 1 200 €", "Ça coûte mille deux cents euros"),
    ("Tom & Jerry", "Tom et Jerry"),
    ("Il fait 30°C", "Il fait trente degrés"),
    ("Il fait 1 °C", "Il fait un degré"),
    ("La chambre n°5", "La chambre numéro cinq"),
    ("mon/ma collègue", "mon ma collègue"),
    ("J'ai eu 18/20", "J'ai eu dix-huit sur vingt"),
    ("Ouvert 24h/24", "Ouvert vingt-quatre heures sur vingt-quatre"),
    ("On fait 50/50", "On fait cinquante cinquante"),
]


@pytest.mark.parametrize("text, spoken", CASES)
def test_symbols_are_written_as_they_are_said(text, spoken):
    assert normalize_for_speech(text) == spoken
    assert normalize_for_speech(spoken) == spoken  # idempotent


def test_an_impossible_date_is_not_read_as_a_date():
    assert "mars" not in normalize_for_speech("Le 45/03/2026")


@pytest.mark.parametrize("name", ["Nguyễn", "Lê", "Señor"])
def test_foreign_letters_stay_on_the_screen(name):
    assert normalize_for_speech(name) == name
