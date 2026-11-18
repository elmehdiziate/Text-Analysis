import re


# Every Project Gutenberg book ends with this line, which contains its exact title.
# It is also our safety switch: files without it are never guessed at.
END_MARKER = re.compile(r"\*\*\* END OF THE PROJECT GUTENBERG EBOOK (.+?) \*\*\*")

# "by Jane Austen", "Emma by Jane Austen", or "by" alone with the name on the next line
BY_LINE = re.compile(r"^(?P<before>.*?)\bby\b[\s,]*(?P<after>.*)$", re.IGNORECASE)

# "with a Preface by ...", "Illustrations by ..." are not the author
NOT_THE_AUTHOR = re.compile(r"(preface|introduction|illustrat|translat|edited|foreword|notes)\s*$", re.IGNORECASE)

# Only the opening of the book is searched for the author
HEADER_LINES = 40

SMALL_WORDS = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to"}


def tidy_title(title):
    # "THE PICTURE OF DORIAN GRAY" -> "The Picture of Dorian Gray"
    if not title.isupper():
        return title
    words = title.lower().split()
    return " ".join(w if i > 0 and w in SMALL_WORDS else w.capitalize() for i, w in enumerate(words))


def find_author(text):
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if line and not line.startswith(("[", "]")):   # skip [Illustration] blocks
            lines.append(line)
        if len(lines) >= HEADER_LINES:
            break

    for i, line in enumerate(lines):
        match = BY_LINE.match(line)
        if not match or NOT_THE_AUTHOR.search(match.group("before")):
            continue
        author = match.group("after") or (lines[i + 1] if i + 1 < len(lines) else "")
        author = author.strip(" ,.;:_*")
        if author:
            return author.title() if author.isupper() else author
    return None


def detect_details(text):
    # Title and author read from a Project Gutenberg file; {} for any other file
    marker = END_MARKER.search(text)
    if not marker:
        return {}
    details = {"title": tidy_title(marker.group(1).strip())}
    author = find_author(text)
    if author:
        details["author"] = author
    return details


def merge_details(detected, typed):
    # What the user typed always wins; remember where each value came from
    metadata, sources = {}, {}
    for field, value in detected.items():
        metadata[field], sources[field] = value, "file"
    for field, value in typed.items():
        metadata[field], sources[field] = value, "user"
    return metadata, sources