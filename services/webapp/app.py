from flask import Flask, render_template, request

from analyser_client import ANALYSES, analyse_batch
from compare import build_books, build_comparison, build_timeline


app = Flask(__name__)

# Cloud Run accepts at most 32 MB per request, so stop a little below that
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024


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

    files = [(f.filename, f.read()) for f in uploads]
    batch = analyse_batch(files, chosen)
    books = build_books(batch["results"])

    return render_template("results.html", batch=batch, books=books,
                           comparison=build_comparison(books),
                           timeline=build_timeline(books, batch["wall_seconds"]))


@app.errorhandler(413)
def too_large(error):
    return render_template("index.html",
                           error="Those files add up to more than 30 MB. Upload them in smaller batches."), 413


if __name__ == "__main__":
    app.run(debug=True, port=5000)