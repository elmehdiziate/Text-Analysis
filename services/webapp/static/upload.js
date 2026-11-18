// Shows chosen files as book spines, adds a row of catalogue fields
// for each one, and keeps the button text in step.
(function () {
  const form = document.getElementById("upload-form");
  const input = document.getElementById("files");
  const dropzone = document.getElementById("dropzone");
  const shelf = document.getElementById("shelf");
  const empty = document.getElementById("shelf-empty");
  const button = document.getElementById("submit");
  const entries = document.getElementById("entries");
  const rows = document.getElementById("entry-rows");
  const colours = ["green", "oxblood", "navy", "mustard", "plum", "slate", "teal", "rust"];

  function titleFrom(name) {
    return name.replace(/\.txt$/i, "")
      .replace(/[_\-]+/g, " ")
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      .replace(/([A-Z])([A-Z][a-z])/g, "$1 $2")
      .trim() || name;
  }

  // One row of catalogue fields per book, in the same order as the files.
  // Values already typed are kept when the selection changes.
  function field(label, name, value, extra) {
    const wrap = document.createElement("label");
    wrap.className = "field field-" + name;
    const text = document.createElement("span");
    text.textContent = label;
    const box = document.createElement("input");
    box.name = name;
    box.value = value || "";
    box.autocomplete = "off";
    Object.assign(box, extra || {});
    wrap.append(text, box);
    return wrap;
  }

  function renderEntries(files) {
    if (!entries || !rows) return;   // page without catalogue fields: just skip them
    const typed = {};
    rows.querySelectorAll(".entry").forEach((row) => {
      typed[row.dataset.file] = {};
      row.querySelectorAll("input").forEach((box) => { typed[row.dataset.file][box.name] = box.value; });
    });
    rows.replaceChildren();
    entries.hidden = files.length === 0;

    files.forEach((file, i) => {
      const keep = typed[file.name] || {};
      const row = document.createElement("div");
      row.className = "entry";
      row.dataset.file = file.name;
      const chip = document.createElement("span");
      chip.className = "entry-chip spine-" + colours[i % colours.length];
      chip.setAttribute("aria-hidden", "true");
      row.append(
        chip,
        // a hint only: left empty, the title printed in the book is used
        field("Title", "title", keep.title, { placeholder: titleFrom(file.name) }),
        field("Author", "author", keep.author),
        field("Year", "year", keep.year, { inputMode: "numeric", maxLength: 4, pattern: "[0-9]{4}", title: "A four-digit year, e.g. 1815" }),
        field("Genre", "genre", keep.genre)
      );
      // genre suggestions come from the <datalist> on the page
      row.querySelector("input[name=genre]").setAttribute("list", "genre-list");
      rows.appendChild(row);
    });
  }

  function render() {
    const files = Array.from(input.files);
    shelf.querySelectorAll(".spine").forEach((s) => s.remove());
    empty.hidden = files.length > 0;

    const largest = Math.max(1, ...files.map((f) => f.size));
    files.forEach((file, i) => {
      const spine = document.createElement("span");
      spine.className = "spine spine-" + colours[i % colours.length];
      spine.style.setProperty("--h", Math.round(150 + 70 * Math.sqrt(file.size / largest)) + "px");
      spine.style.setProperty("--i", i);
      spine.title = file.name;
      const title = document.createElement("span");
      title.className = "spine-title";
      title.textContent = titleFrom(file.name);
      spine.appendChild(title);
      shelf.appendChild(spine);
    });

    renderEntries(files);

    button.textContent = files.length === 0 ? "Analyse books"
      : files.length === 1 ? "Analyse 1 book" : "Analyse " + files.length + " books";
  }

  input.addEventListener("change", render);

  ["dragenter", "dragover"].forEach((type) =>
    dropzone.addEventListener(type, (e) => { e.preventDefault(); dropzone.classList.add("is-over"); }));
  ["dragleave", "drop"].forEach((type) =>
    dropzone.addEventListener(type, () => dropzone.classList.remove("is-over")));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    if (e.dataTransfer && e.dataTransfer.files.length) {
      input.files = e.dataTransfer.files;
      render();
    }
  });

  form.addEventListener("submit", () => {
    const count = input.files.length;
    if (!count) return;               // let the server explain what is missing
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
    button.textContent = "Analysing " + (count === 1 ? "1 book" : count + " books");
    shelf.classList.add("is-working");
  });

  // Coming back with the browser's back button: reset the button
  window.addEventListener("pageshow", () => {
    button.disabled = false;
    button.removeAttribute("aria-busy");
    shelf.classList.remove("is-working");
    render();
  });

  render();
})();