import re
from collections import Counter
from itertools import chain
import statistics

# Stop words given in the coursework brief (Figure 1)
STOP_WORDS = {
    "i", "me", "my", "myself", "we", "our", "ours", "ourselves", "you", "your",
    "yours", "yourself", "yourselves", "he", "him", "his", "himself", "she",
    "her", "hers", "herself", "it", "its", "itself", "they", "them", "their",
    "theirs", "themselves", "what", "which", "who", "whom", "this", "that",
    "these", "those", "am", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "having", "do", "does", "did", "doing", "a", "an",
    "the", "and", "but", "if", "or", "because", "as", "until", "while", "of",
    "at", "by", "for", "with", "about", "against", "between", "into", "through",
    "during", "before", "after", "above", "below", "to", "from", "up", "down",
    "in", "out", "on", "off", "over", "under", "again", "further", "then",
    "once", "here", "there", "when", "where", "why", "how", "all", "any",
    "both", "each", "few", "more", "most", "other", "some", "such", "no", "nor",
    "not", "only", "own", "same", "so", "than", "too", "very", "s", "t", "can",
    "will", "just", "don", "should", "now",
}


# Cleaning 

# Curly quotes and other typographic characters
CHAR_REPLACEMENTS = {
    "“": '"',    # left double quote
    "”": '"',    # right double quote
    "‘": "'",    # left single quote
    "’": "'",    # right single quote / apostrophe
    "—": " ",    # em dash
    "…": "...",  # ellipsis
}

# Everything from this line onwards is the Gutenberg licence
GUTENBERG_END_MARKER = "*** END OF THE PROJECT GUTENBERG EBOOK"


# Sentence splitting 

# Abbreviations whose "." does not end a sentence (initials except "I", and titles)
ABBREVIATION_PATTERN = re.compile(
    r"\b([A-HJ-Z]|Mr|Mrs|Ms|Dr|St|Mme|Mlle|Messrs|Jr|Sr|Prof|Rev|Col|Capt|Gen|Lt|Sgt|Hon|Co)\."
)

# Whitespace after . ! ? (or after a closing quote), followed by a capital or digit
SENTENCE_BOUNDARY = re.compile(
    r"""(?:(?<=[.!?])|(?<=[.!?]["']))\s+(?=["']?[A-Z0-9])"""
)

PLACEHOLDER = "<DOT>"


# Contractions

LETTER = r"[^\W\d_]"   # any letter, including accented ones

# Contractions that no general rule can expand
IRREGULAR_CONTRACTIONS = {
    "won't":  "will not",
    "can't":  "can not",
    "shan't": "shall not",
    "ain't":  "is not",
    "let's":  "let us",
    "y'all":  "you all",
    "'tis":   "it is",
    "'twas":  "it was",
}

# General endings that work on any word ('d is handled separately)
CONTRACTION_SUFFIXES = {
    "n't": " not",
    "'ll": " will",
    "'re": " are",
    "'m":  " am",
    "'ve": " have",
}

# Words that can come before a contracted 'd
D_SUBJECTS = {
    "i", "you", "he", "she", "it", "we", "they", "who", "that", "there",
    "what", "where", "how", "why", "when", "this", "one", "nobody",
    "somebody", "someone", "everyone", "everybody", "anyone", "anybody",
}

# Past participles not ending in -ed ("I'd gone" means "I had gone")
IRREGULAR_PARTICIPLES = {
    "been", "gone", "seen", "done", "had", "taken", "given", "written", "known", "made",
    "got", "gotten", "thought", "brought", "bought", "caught", "taught", "found", "left",
    "lost", "heard", "said", "told", "sold", "held", "kept", "felt", "met", "sent", "spent",
    "built", "meant", "slept", "stood", "understood", "forgotten", "eaten", "fallen",
    "driven", "spoken", "broken", "chosen", "risen", "stolen", "frozen", "woken", "beaten",
    "hidden", "ridden", "bitten", "shown", "grown", "thrown", "flown", "drawn", "worn",
    "torn", "born", "sworn", "begun", "sung", "swum", "drunk", "rung", "sunk", "won",
    "fought", "sought", "struck", "stuck", "hung", "dug", "led", "fed", "fled", "lit",
    "sat", "shot", "paid", "laid", "lain", "lent", "dealt", "slain", "forgiven", "mistaken",
}

HAD_SIGNALS = {"better", "best"}
WOULD_SIGNALS = {"rather", "sooner", "have", "like", "love", "prefer"}

# Words that can sit between 'd and the verb ("she'd never been")
SKIPPABLE_ADVERBS = [
    "never", "already", "just", "always", "ever", "not", "often", "once", "only",
    "really", "also", "almost", "nearly", "long", "probably", "certainly", "quite",
    "all", "both", "since", "scarcely", "hardly",
]

IRREGULAR_PATTERN = re.compile(
    rf"(?<!{LETTER})(" + "|".join(re.escape(k) for k in IRREGULAR_CONTRACTIONS) + rf")(?!{LETTER})"
)
SUFFIX_PATTERN = re.compile(rf"(?<={LETTER})(n't|'ll|'re|'m|'ve)(?!{LETTER})")

# Group 1: word before 'd. Group 2: first word after it, skipping adverbs
D_PATTERN = re.compile(
    rf"(?<!{LETTER})({LETTER}+)'d(?!{LETTER})"
    rf"(?=(?:\s+(?:{'|'.join(SKIPPABLE_ADVERBS)}))*\s+({LETTER}+))?"
)


SENTENCE_BUCKETS = [(1, 5), (6, 10), (11, 20), (21, 30), (31, 40), (41, 60), (61, None)]


# Functions

def load_text(filename):
    with open(filename, "r", encoding="utf-8-sig") as file:
        return file.read()


def strip_gutenberg_licence(text):
    position = text.find(GUTENBERG_END_MARKER)
    if position == -1:
        return text
    return text[:position]


def clean_text(text):
    for old, new in CHAR_REPLACEMENTS.items():
        text = text.replace(old, new)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def split_sentences(text):
    # Hide abbreviation dots so they are not treated as sentence ends
    protected = ABBREVIATION_PATTERN.sub(lambda m: m.group(1) + PLACEHOLDER, text)
    pieces = SENTENCE_BOUNDARY.split(protected)

    sentences = []
    for piece in pieces:
        piece = piece.replace(PLACEHOLDER, ".").strip()
        if piece:
            sentences.append(piece)
    return sentences


def had_or_would(next_word):
    if next_word is None:
        return " would"
    if next_word in HAD_SIGNALS or next_word in IRREGULAR_PARTICIPLES:
        return " had"
    if next_word in WOULD_SIGNALS:
        return " would"
    if next_word.endswith("ed") and not next_word.endswith("eed"):
        return " had"
    return " would"


def resolve_d(match):
    word_before = match.group(1)
    next_word = match.group(2)
    # Not a subject: old past-tense spelling like "know'd", so just drop the apostrophe
    if word_before not in D_SUBJECTS:
        return word_before + "d"
    return word_before + had_or_would(next_word)


def expand_contractions(sentence):
    sentence = IRREGULAR_PATTERN.sub(lambda m: IRREGULAR_CONTRACTIONS[m.group(1)], sentence)
    sentence = SUFFIX_PATTERN.sub(lambda m: CONTRACTION_SUFFIXES[m.group(1)], sentence)
    sentence = D_PATTERN.sub(resolve_d, sentence)
    return sentence


def tokenize(sentence):
    sentence = expand_contractions(sentence.lower())
    return re.findall(rf"{LETTER}+", sentence)


def prepare(text):
    text = strip_gutenberg_licence(text)
    text = clean_text(text)
    sentences = split_sentences(text)

    result = []
    for sentence in sentences:
        result.append(tokenize(sentence))
    return result




def sentence_buckets(lengths):
    # How many sentences fall in each length range
    buckets = []
    for low, high in SENTENCE_BUCKETS:
        if high is None:
            label = f"{low}+"
            count = sum(1 for n in lengths if n >= low)
        else:
            label = f"{low}-{high}"
            count = sum(1 for n in lengths if low <= n <= high)
        buckets.append({"range": label, "count": count})
    return buckets


def text_stats(sentences):
    # Style measures stored in the catalogue (A4) for the A5 reports
    words = list(chain.from_iterable(sentences))
    counts = Counter(words)
    lengths = [len(s) for s in sentences if s]
    return {
        "word_count": len(words),
        "sentence_count": len(lengths),
        "unique_words": len(counts),
        # words used exactly once: a common measure of vocabulary richness
        "hapax_count": sum(1 for c in counts.values() if c == 1),
        "avg_word_length": statistics.mean(len(w) for w in words) if words else 0,
        "longest_sentence": max(lengths, default=0),
        "sentence_length_buckets": sentence_buckets(lengths),
    }



# Text Analyzer functions

def word_frequency(sentences, top_n=50):
    words = chain.from_iterable(sentences)
    filtered_words = (word for word in words if word not in STOP_WORDS)
    return Counter(filtered_words).most_common(top_n)

def sentences_start(sentences, top_n=30):
    first_words = (s[0] for s in sentences if s)
    return Counter(first_words).most_common(top_n)

def sentence_length_stats(sentences):
    lengths = [len(s) for s in sentences if s]   

    if not lengths:             
        return {"mean": 0, "median": 0, "std_dev": 0}

    return {
        "mean": statistics.mean(lengths),
        "median": statistics.median(lengths),
        "std_dev": statistics.pstdev(lengths),
    }

# wrappers
def analyse_word_frequency(filename, top_n=50):
    content = load_text(filename)
    result = prepare(content)
    return word_frequency(result, top_n)

def analyse_sentence_starts(filename, top_n=30):
    content = load_text(filename)
    result = prepare(content)
    return sentences_start(result,top_n)

def analyse_sentence_lengths(filename):
    content = load_text(filename)
    result = prepare(content)
    return sentence_length_stats(result)
    
