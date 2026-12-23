from stt_eval import text


def test_words_fold_diacritics_and_punctuation():
    # A reference typed without ë/ç must match a transcript with them.
    assert text.words("Mirë, si jeni? Çfarë?") == text.words("mire si jeni cfare")


def test_words_keep_the_apostrophe_of_s():
    assert text.words("S\u2019kam kohë") == ["s'kam", "kohe"]


def test_edit_distance_counts_words():
    assert text.edit_distance(["po", "po"], ["po"]) == 1
    assert text.edit_distance(["jo", "nuk", "e", "dua"], ["jo", "e", "dua"]) == 1
    assert text.edit_distance([], ["alo"]) == 1


def test_flip_catches_a_dropped_negation():
    assert text.flipped("Jo, nuk e dua tani.", "Jo, e dua tani.") is False  # both still have "jo"
    assert text.flipped("S'kam kohë sot.", "Kam kohë sot.") is True
    assert text.flipped("Nuk më intereson.", "Më intereson.") is True


def test_yes_no():
    assert text.yes_no("Po, dërgoje.") == "po"
    assert text.yes_no("Jo, faleminderit.") == "jo"
    assert text.yes_no("Sa kushton?") == ""


def test_numbers_in_digits_and_words():
    assert text.numbers("pas orës pesë") == ["pesë"]
    assert text.numbers("20 litra") == ["20"]
    assert text.numbers("pas orës pesë") != text.numbers("pas orës tre")
