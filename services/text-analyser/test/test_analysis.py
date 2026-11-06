import sys
from pathlib import Path

import pytest

# Make text_analyser.py (one folder up) importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from text_analyser import (
    analyse_word_frequency,
    analyse_sentence_starts,
    analyse_sentence_lengths,
)

TINY = Path(__file__).parent / "fixtures" / "tiny.txt"


def write_file(tmp_path, text):
    path = tmp_path / "sample.txt"
    path.write_text(text, encoding="utf-8")
    return path



def test_word_frequency_top_word():
    result = analyse_word_frequency(TINY)
    assert result[0] == ("apples", 4)


def test_word_frequency_excludes_stop_words():
    words = [word for word, count in analyse_word_frequency(TINY)]
    assert "the" not in words
    assert "he" not in words


def test_word_frequency_contraction_expanded():
    # "didn't" becomes "did not", both stop words, so "didn" must not appear
    words = [word for word, count in analyse_word_frequency(TINY)]
    assert "didn" not in words


def test_word_frequency_respects_top_n():
    assert len(analyse_word_frequency(TINY, top_n=3)) == 3


def test_word_frequency_fewer_words_than_top_n():
    # tiny.txt has only 14 non-stop words, so asking for 50 returns 14
    assert len(analyse_word_frequency(TINY, top_n=50)) == 14


# Sentence starts 

def test_sentence_starts_counts():
    result = dict(analyse_sentence_starts(TINY))
    assert result == {"mr": 2, "he": 2, "why": 1, "mrs": 1, "the": 1}


def test_sentence_starts_respects_top_n():
    assert len(analyse_sentence_starts(TINY, top_n=2)) == 2


def test_sentence_starts_default_is_30(tmp_path):
    # 40 sentences, each starting with a different word (Alpha, Alphaa, Alphaaa, ...)
    text = " ".join(f"Alpha{'a' * i} is here." for i in range(40))
    path = write_file(tmp_path, text)
    assert len(analyse_sentence_starts(path)) == 30


def test_sentence_starts_skips_sentences_without_words(tmp_path):
    # "1." has no words after tokenising and must not crash
    path = write_file(tmp_path, "1. 2. The end.")
    assert analyse_sentence_starts(path) == [("the", 1)]


# Sentence lengths 

def test_sentence_lengths_tiny():
    result = analyse_sentence_lengths(TINY)
    assert result["mean"] == pytest.approx(5.142857, rel=1e-5)
    assert result["median"] == 5
    assert result["std_dev"] == pytest.approx(1.958758, rel=1e-5)


def test_sentence_lengths_single_sentence(tmp_path):
    path = write_file(tmp_path, "One short sentence here.")
    result = analyse_sentence_lengths(path)
    assert result == {"mean": 4, "median": 4, "std_dev": 0}


def test_sentence_lengths_empty_file(tmp_path):
    path = write_file(tmp_path, "")
    assert analyse_sentence_lengths(path) == {"mean": 0, "median": 0, "std_dev": 0}


# Text preparation (through the wrappers)

def test_gutenberg_licence_removed(tmp_path):
    text = ("Apple pie is good. Apple tart too.\n"
            "*** END OF THE PROJECT GUTENBERG EBOOK TEST ***\n"
            "Gutenberg licence Gutenberg licence Gutenberg licence.")
    path = write_file(tmp_path, text)
    words = [word for word, count in analyse_word_frequency(path)]
    assert "gutenberg" not in words
    assert "apple" in words


def test_abbreviations_do_not_split_sentences(tmp_path):
    path = write_file(tmp_path, "Mr. Smith met Dr. Jones. They talked.")
    result = analyse_sentence_lengths(path)
    # 2 sentences: 5 words and 2 words
    assert result["mean"] == pytest.approx(3.5)


def test_curly_quotes_and_bom_handled(tmp_path):
    path = tmp_path / "bom.txt"
    path.write_text("“Hello there,” she said. It’s fine.", encoding="utf-8-sig")
    starts = dict(analyse_sentence_starts(path))
    assert starts == {"hello": 1, "it": 1}