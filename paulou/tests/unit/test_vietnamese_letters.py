"""Vietnamese letters for eSpeak (Decision Log D85)."""

import pytest

from stages.vietnamese_letters import drop_vietnamese_marks


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Nguyễn", "Nguyen"),
        ("Je m'appelle Đinh Thị Quỳnh Khánh.", "Je m'appelle Dinh Thi Quynh Khánh."),
        ("Hưng habite à Đà Nẵng", "Hung habite à Dà Nang"),
        ("Nguye\u0302\u0303n", "Nguyen"),  # typed with combining marks
    ],
)
def test_vietnamese_marks_are_dropped(text, expected):
    assert drop_vietnamese_marks(text) == expected


@pytest.mark.parametrize("text", ["Lê", "Señor", "où ça ? à l'hôtel, Noël, cœur, garçon", "São Paulo", "Zoë"])
def test_other_letters_are_kept(text):
    assert drop_vietnamese_marks(text) == text
