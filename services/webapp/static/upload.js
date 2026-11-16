// Shows chosen files as book spines and keeps the button text in step.
(function () {
  const form = document.getElementById("upload-form");
  const input = document.getElementById("files");
  const dropzone = document.getElementById("dropzone");
  const shelf = document.getElementById("shelf");
  const empty = document.getElementById("shelf-empty");
  const button = document.getElementById("submit");
  const colours = ["green", "oxblood", "navy", "mustard", "plum", "slate", "teal", "rust"];

  function titleFrom(name) {
    return name.replace(/\.txt$/i, "")
      .replace(/[_\-]+/g, " ")
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      .replace(/([A-Z])([A-Z][a-z])/g, "$1 $2")
      .trim() || name;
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
