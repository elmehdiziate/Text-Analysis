import functions_framework

from text_analyser import prepare, word_frequency, sentences_start, sentence_length_stats

ANALYSES = {
    "word_frequency": word_frequency,
    "sentence_starts": sentences_start,
    "sentence_lengths": sentence_length_stats,
}


@functions_framework.http
def analyse(request):
    if request.method != "POST":
        return {"error": "Use POST with a file upload."}, 405

    uploaded = request.files.get("file")
    if uploaded is None:
        return {"error": "No file uploaded. Send the text file in a form field called 'file'."}, 400

    try:
        text = uploaded.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        return {"error": "File is not valid UTF-8 text."}, 400

    analyses_field = request.form.get("analyses", "")
    requested = [name.strip() for name in analyses_field.split(",") if name.strip()]
    if not requested:
        requested = list(ANALYSES)  

    for name in requested:
        if name not in ANALYSES:
            return {"error": f"Unknown analysis: {name}", "valid_analyses": list(ANALYSES)}, 400

    sentences = prepare(text)
    results = {}
    for name in requested:
        results[name] = ANALYSES[name](sentences)

    return {
        "filename": uploaded.filename,
        "analyses_run": requested,
        "results": results,
    }