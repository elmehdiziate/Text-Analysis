# The list of Stop Words given
import re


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

# Curly quotes and other typographic characters
CHAR_REPLACEMENTS = {
    "\u201c": '"',  
    "\u201d": '"',    
    "\u2018": "'",    
    "\u2019": "'",  
    "\u2014": " ",    
    "\u2026": "...",  
}

# Whitespace characters to turn into a single space
WHITESPACE_CHARS = ["\n", "\r", "\t"]

# Everything from this line onwards is the Gutenberg licence, not the book
GUTENBERG_END_MARKER = "*** END OF THE PROJECT GUTENBERG EBOOK"

def load_text(filename):
    with open(filename, "r", encoding="utf-8-sig") as file:
        content = file.read()
        print("before cleaning: ")
        content = strip_gutenberg_licence(content)
        print("after cleaning: ")
        content = clean_text(content)
        print(repr(content[-300:]))

def clean_text(text):
    for old, new in CHAR_REPLACEMENTS.items():
        text = text.replace(old, new)
    text = re.sub(r"\s+", " ", text)    
    return text.strip()           


def strip_gutenberg_licence(text):
    position = text.find(GUTENBERG_END_MARKER) 
    if position == -1:                          
        return text                             
    return text[:position]                       

    
    
if __name__ == "__main__":
    load_text("../../sample_texts/Emma.txt")

