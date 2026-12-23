// File inputs: replace the browser's "Choose File / No file chosen" chrome with a control that
// follows the design (outline button + chosen file name) and speaks the interface language.
// The native input stays in the page, visually hidden but focusable, so keyboard use, screen
// readers, the form's <label for> and "required" validation keep working. Without JavaScript the
// input keeps its CSS-only styling (::file-selector-button in asocio.css).
(function () {
  "use strict";
  var ICON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>' +
    '<path d="m17 8-5-5-5 5"/><path d="M12 3v12"/></svg>';

  function text(key, fallback) {
    return document.body.getAttribute("data-fisier-" + key) || fallback;
  }

  function el(tag, cls) {
    var e = document.createElement(tag);
    e.className = cls;
    return e;
  }

  function enhance(input) {
    if (input.closest(".file-pick")) return;
    var form = input.closest("form");
    var inField = !!input.closest(".fields, .form");
    var small = !inField && !!(form && form.querySelector(".btn-sm"));

    var wrap = el("label", "file-pick" + (inField ? " file-pick-field" : "") + (small ? " file-pick-sm" : ""));
    var btn = el("span", "file-btn");
    btn.setAttribute("aria-hidden", "true");
    var btnText = el("span", "");
    btn.innerHTML = ICON;
    btn.appendChild(btnText);
    var name = el("span", "file-name");
    name.setAttribute("aria-hidden", "true");

    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    wrap.appendChild(btn);
    wrap.appendChild(name);
    input.removeAttribute("style");

    function update() {
      var files = input.files || [];
      if (!files.length) {
        btnText.textContent = text("alege", "Choose file");
        name.textContent = text("niciunul", "No file chosen");
        name.removeAttribute("title");
        wrap.classList.remove("has-file");
      } else {
        btnText.textContent = text("schimba", "Change file");
        name.textContent = files.length === 1 ? files[0].name : text("multe", "{n} files").replace("{n}", files.length);
        name.title = Array.prototype.map.call(files, function (f) { return f.name; }).join(", ");
        wrap.classList.add("has-file");
      }
    }
    input.addEventListener("change", update);
    if (form) form.addEventListener("reset", function () { setTimeout(update, 0); });
    update();
  }

  function init() {
    Array.prototype.forEach.call(document.querySelectorAll('input[type="file"]:not([data-simplu])'), enhance);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
