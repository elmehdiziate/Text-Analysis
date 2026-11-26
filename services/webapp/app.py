from datetime import datetime

from flask import Flask, render_template, request

from analyser_client import ANALYSES, analyse_batch
from compare import build_books, build_comparison, build_timeline, cache_summary
from reports import library_report



app = Flask(__name__)

# Cloud Run accepts at most 32 MB per request, so stop a little below that
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024

# Catalogue details the user can type in for each book
METADATA_FIELDS = ["title", "author", "year", "genre"]


@app.template_filter("catalogue_date")
def catalogue_date(value):
    # "2026-11-16T21:02:53+00:00" -> "16 Nov 2026 at 21:02"
    moment = datetime.fromisoformat(value)
    return f"{moment.day} {moment:%b %Y} at {moment:%H:%M}"


def read_metadata(form, count):
    # The upload page sends one title, author, year and genre per file,
    # in the same order as the files
    columns = {field: form.getlist(field) for field in METADATA_FIELDS}
    metadata = []
    for i in range(count):
        book = {}
        for field in METADATA_FIELDS:
            values = columns[field]
            if i < len(values) and values[i].strip():
                book[field] = values[i].strip()
        metadata.append(book)
    return metadata


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/analyse")
def analyse():
    # Several files arrive under the same field name, so use getlist
    uploads = [f for f in request.files.getlist("files") if f.filename]
    if not uploads:
        return render_template("index.html", error="Choose at least one text file to analyse."), 400

    # Ignore anything that is not one of our three analyses
    chosen = [a for a in request.form.getlist("analyses") if a in ANALYSES]
    if not chosen:
        return render_template("index.html", error="Choose at least one analysis to run."), 400

    metadata = read_metadata(request.form, len(uploads))
    books_in = [(f.filename, f.read(), metadata[i]) for i, f in enumerate(uploads)]
    batch = analyse_batch(books_in, chosen)
    books = build_books(batch["results"])

    return render_template("results.html", batch=batch, books=books,
                           comparison=build_comparison(books),
                           timeline=build_timeline(books, batch["wall_seconds"]),
                           summary=cache_summary(books))


@app.get("/insights")
def insights():
    # Library-wide statistics, read from the BigQuery warehouse
    try:
        report = library_report()
    except Exception as error:
        print(f"BigQuery unavailable: {error}")
        return render_template("insights.html", report=None), 503
    return render_template("insights.html", report=report)

@app.errorhandler(413)
def too_large(error):
    return render_template("index.html",
                           error="Those files add up to more than 30 MB. Upload them in smaller batches."), 413


if __name__ == "__main__":
    app.run(debug=True, port=5000)