// The upload form: files can be dropped anywhere on the page or chosen,
// added in several goes, and removed one by one. Each file gets a row with
// optional catalogue fields and a bar comparing its size with the others.
(function () {
  const form = document.getElementById("upload-form");
  const input = document.getElementById("files");
  const dropText = document.getElementById("drop-text");
  const skipped = document.getElementById("drop-skipped");
  const entries = document.getElementById("entries");
  const rows = document.getElementById("entry-rows");
  const summary = document.getElementById("files-summary");
  const clear = document.getElementById("clear");
  const button = document.getElementById("submit");
  const buttonText = document.getElementById("submit-text");
  const hint = document.getElementById("submit-hint");
  const stat = (id) => document.getElementById("stat-" + id);
  const limitFill = document.getElementById("limit-fill");
  const limitNote = document.getElementById("limit-note");

  const LIMIT = 30 * 1024 * 1024;
  const MAX_INSTANCES = 15;   // the analyser's --max-instances
  const DROP_TEXT = dropText.innerHTML;
  let chosen = [];        // the files in the form, in the order they were added
  let dragDepth = 0;      // dragenter/dragleave fire for every child element

  const key = (f) => f.name + "|" + f.size + "|" + f.lastModified;
  const isText = (f) => /\.txt$/i.test(f.name) || f.type === "text/plain";

  function titleFrom(name) {
    return name.replace(/\.txt$/i, "")
      .replace(/[_\-]+/g, " ")
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      .replace(/([A-Z])([A-Z][a-z])/g, "$1 $2")
      .trim() || name;
  }

  function size(bytes) {
    if (!bytes) return "0 KB";
    return bytes < 1024 * 1024 ? Math.max(1, Math.round(bytes / 1024)) + " KB" : (bytes / 1024 / 1024).toFixed(1) + " MB";
  }

  // The real <input type="file"> is what the form sends, so keep it in step with our list
  function sync() {
    const transfer = new DataTransfer();
    chosen.forEach((f) => transfer.items.add(f));
    input.files = transfer.files;
  }

  function add(files) {
    const known = new Set(chosen.map(key));
    const refused = [];
    const added = [];
    Array.from(files).forEach((f) => {
      if (!isText(f)) refused.push(f.name);
      else if (!known.has(key(f))) { chosen.push(f); known.add(key(f)); added.push(key(f)); }
    });
    skipped.hidden = refused.length === 0;
    skipped.textContent = refused.length
      ? "Not added: " + refused.join(", ") + ". Only .txt files can be analysed." : "";
    sync();
    render(new Set(added));
  }

  function remove(row) {
    row.classList.add("is-leaving");
    // wait for the fade, then drop the file
    setTimeout(() => {
      chosen = chosen.filter((f) => key(f) !== row.dataset.key);
      sync();
      render(new Set());
    }, matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 160);
  }

  function cell(className) {
    const td = document.createElement("td");
    td.className = className;
    return td;
  }

  // One input per catalogue field; on small screens the label comes from data-label
  function field(label, name, value, file, extra) {
    const td = cell("field-cell");
    td.dataset.label = label;
    const box = document.createElement("input");
    box.className = "input";
    box.name = name;
    box.value = value || "";
    box.autocomplete = "off";
    box.setAttribute("aria-label", label + " of " + file);
    Object.assign(box, extra || {});
    td.appendChild(box);
    return td;
  }

  function render(fresh) {
    // keep what was already typed
    const typed = {};
    rows.querySelectorAll("tr").forEach((row) => {
      typed[row.dataset.key] = {};
      row.querySelectorAll("input").forEach((box) => { typed[row.dataset.key][box.name] = box.value; });
    });
    rows.replaceChildren();
    entries.hidden = chosen.length === 0;

    const largest = Math.max(1, ...chosen.map((f) => f.size));
    let order = 0;
    chosen.forEach((file) => {
      const k = key(file);
      const keep = typed[k] || {};
      const row = document.createElement("tr");
      row.dataset.key = k;
      if (fresh.has(k)) {
        row.classList.add("is-new");
        row.style.setProperty("--i", order++);   // new rows arrive one after another
      }

      // file name, with its size and a bar comparing it to the largest file underneath
      const name = cell("file-name");
      name.innerHTML = '<span class="file-label"></span><span class="file-size"><span class="size-value"></span><span class="size-track"><span class="size-fill"></span></span></span>';
      name.querySelector(".file-label").textContent = file.name;
      name.title = file.name;
      name.querySelector(".size-value").textContent = size(file.size);
      name.querySelector(".size-fill").style.width = Math.max(4, 100 * file.size / largest) + "%";

      const removeCell = cell("remove-cell");
      const x = document.createElement("button");
      x.type = "button";
      x.className = "remove";
      x.setAttribute("aria-label", "Remove " + file.name);
      x.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8"/></svg>';
      x.addEventListener("click", () => remove(row));
      removeCell.appendChild(x);

      row.append(
        name,
        // a hint only: left blank, the title printed in the book is used
        field("Title", "title", keep.title, file.name, { placeholder: titleFrom(file.name) }),
        field("Author", "author", keep.author, file.name),
        field("Year", "year", keep.year, file.name, { inputMode: "numeric", maxLength: 4, pattern: "[0-9]{4}", title: "A four-digit year, for example 1815" }),
        field("Genre", "genre", keep.genre, file.name),
        removeCell
      );
      // genre suggestions come from the <datalist> on the page
      row.querySelector("input[name=genre]").setAttribute("list", "genre-list");
      rows.appendChild(row);
    });

    const total = chosen.reduce((sum, f) => sum + f.size, 0);
    const over = total > LIMIT;

    // the batch card: live figures for what is about to be sent
    const biggest = chosen.reduce((a, f) => (!a || f.size > a.size ? f : a), null);
    stat("files").textContent = chosen.length;
    stat("largest").textContent = biggest ? titleFrom(biggest.name) : "None yet";
    stat("largest").title = biggest ? biggest.name + ", " + size(biggest.size) : "";
    stat("instances").textContent = Math.min(chosen.length, MAX_INSTANCES);
    limitFill.style.width = Math.min(100, 100 * total / LIMIT) + "%";
    limitFill.classList.toggle("is-over", over);
    limitNote.textContent = (total / 1024 / 1024).toFixed(1) + " MB of the 30 MB limit";
    summary.textContent = chosen.length + (chosen.length === 1 ? " file, " : " files, ") + size(total);
    buttonText.textContent = chosen.length === 0 ? "Analyse books"
      : chosen.length === 1 ? "Analyse 1 book" : "Analyse " + chosen.length + " books";
    hint.textContent = chosen.length === 0 ? "Choose at least one file."
      : over ? "That is over the 30 MB limit. Remove some files first." : "";
    hint.classList.toggle("is-error", over);
    button.disabled = over;
  }

  // Choosing files adds them to the list instead of replacing it
  input.addEventListener("change", () => add(input.files));
  clear.addEventListener("click", () => { chosen = []; sync(); render(new Set()); skipped.hidden = true; });

  // Files can be dropped anywhere on the page
  const hasFiles = (e) => e.dataTransfer && Array.from(e.dataTransfer.types).includes("Files");
  window.addEventListener("dragenter", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    dragDepth++;
    const count = e.dataTransfer.items.length;
    dropText.textContent = count > 1 ? "Release to add " + count + " files" : "Release to add the file";
    document.body.classList.add("is-dragging");
  });
  window.addEventListener("dragover", (e) => { if (hasFiles(e)) e.preventDefault(); });
  window.addEventListener("dragleave", () => {
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) { document.body.classList.remove("is-dragging"); dropText.innerHTML = DROP_TEXT; }
  });
  window.addEventListener("drop", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    dragDepth = 0;
    document.body.classList.remove("is-dragging");
    dropText.innerHTML = DROP_TEXT;
    add(e.dataTransfer.files);
  });

  form.addEventListener("submit", (e) => {
    if (!chosen.length) return;          // let the server explain what is missing
    if (button.disabled) { e.preventDefault(); return; }
    button.disabled = true;
    form.classList.add("is-working");    // every size bar turns into a running stripe
    buttonText.textContent = "Analysing " + (chosen.length === 1 ? "1 book" : chosen.length + " books");
    hint.textContent = "All files are analysed at the same time.";
  });

  // Coming back with the browser's back button: start from what the input still holds
  window.addEventListener("pageshow", () => {
    form.classList.remove("is-working");
    button.disabled = false;
    chosen = Array.from(input.files);
    render(new Set());
  });
})();
