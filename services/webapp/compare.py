import re


# Book cloth colours for the spines, used in turn
SPINE_COLOURS = ["green", "oxblood", "navy", "mustard", "plum", "slate", "teal", "rust"]


def display_name(filename):
    # "AStudyInScarlet.txt" -> "A Study In Scarlet"
    name = re.sub(r"\.txt$", "", filename, flags=re.IGNORECASE)
    name = re.sub(r"[_\-]+", " ", name)
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)       # aB -> a B
    name = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", name)  # AStudy -> A Study
    return name.strip() or filename


def spine_height(size, largest):
    # Bigger file, taller spine (square root so small books stay visible)
    if not size or not largest:
        return 150
    return round(130 + 110 * (size / largest) ** 0.5)


def book_title(result):
    # A title from the catalogue wins over one guessed from the filename
    catalogue = result.get("catalogue") or {}
    title = (catalogue.get("metadata") or {}).get("title")
    return title or display_name(result["filename"])


def build_books(results):
    largest = max((r["size_bytes"] for r in results), default=0)
    books = []
    for i, result in enumerate(results):
        book = dict(result)
        book["title"] = book_title(result)
        book["colour"] = SPINE_COLOURS[i % len(SPINE_COLOURS)]
        book["anchor"] = f"book-{i + 1}"
        book["height"] = spine_height(result["size_bytes"], largest)
        # Other names this exact file has been uploaded under
        catalogue = result.get("catalogue") or {}
        book["other_names"] = [n for n in catalogue.get("filenames", []) if n != result["filename"]]
        books.append(book)
    return books


def cache_summary(books):
    # How much of the batch came from the catalogue, and how much work that skipped
    cached = [b for b in books if b["ok"] and b.get("cached")]
    fresh = [b for b in books if b["ok"] and b.get("cached") is False]
    skipped = sum((b.get("catalogue") or {}).get("analysis_seconds") or 0 for b in cached)
    return {
        "known": any(b.get("cached") is not None for b in books),   # False before A4 is deployed
        "cached": len(cached),
        "fresh": len(fresh),
        "skipped_seconds": skipped,
    }


def length_rows(books):
    # One bar per book, scaled to the longest mean in the batch
    rows = [b for b in books if "sentence_lengths" in b["results"]]
    longest = max((b["results"]["sentence_lengths"]["mean"] for b in rows), default=0) or 1

    result = []
    for b in rows:
        stats = b["results"]["sentence_lengths"]
        result.append({
            "book": b,
            "mean": stats["mean"],
            "median": stats["median"],
            "std_dev": stats["std_dev"],
            "mean_pct": stats["mean"] / longest * 100,
            "median_pct": stats["median"] / longest * 100,
        })
    return result


def shared_words(books):
    # Words that appear in the top 50 of every book, most used first
    if len(books) < 2:
        return []
    word_sets = [{word for word, count in b["results"]["word_frequency"]} for b in books]
    common = set.intersection(*word_sets)

    totals = {}
    for word in common:
        totals[word] = sum(dict(b["results"]["word_frequency"])[word] for b in books)
    return sorted(totals.items(), key=lambda item: item[1], reverse=True)


def axis_ticks(total):
    # Pick a tick spacing that gives at most 6 labels along the axis
    for step in [0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60]:
        if total / step <= 6:
            break
    ticks = []
    value = 0
    while value <= total + 1e-9:
        ticks.append({"label": f"{value:g} s", "pct": value / total * 100})
        value = round(value + step, 6)
    return ticks


def build_timeline(books, wall_seconds):
    # One lane per book: where its request started and how long it took,
    # as percentages of the whole batch so the bars line up on one axis
    total = wall_seconds or 1
    lanes = []
    for b in books:
        lanes.append({
            "book": b,
            "left_pct": b["started_at"] / total * 100,
            "width_pct": max(b["seconds"] / total * 100, 0.6),   # always visible
            "seconds": b["seconds"],
        })
    return {"lanes": lanes, "ticks": axis_ticks(total)}


def build_comparison(books):
    # Only books that were analysed successfully are compared
    ok = [b for b in books if b["ok"]]
    with_words = [b for b in ok if "word_frequency" in b["results"]]
    with_starts = [b for b in ok if "sentence_starts" in b["results"]]

    return {
        "length_rows": length_rows(ok),
        "top_words": [{"book": b, "words": b["results"]["word_frequency"][:10]} for b in with_words],
        "shared": shared_words(with_words),
        "openers": [{"book": b, "words": b["results"]["sentence_starts"][:5]} for b in with_starts],
        "failed_count": len(books) - len(ok),
    }