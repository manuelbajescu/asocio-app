// Review of a list read from photos. The server checks everything again; this only saves round trips:
// picking a reading fills the field and answers the question, and the counter and the button keep up.
(function () {
  "use strict";
  var form = document.querySelector("[data-asistent-verifica]");
  if (!form) return;
  var stare = form.querySelector("[data-stare]");
  var importa = form.querySelector("[data-importa]");
  var nimicNou = importa.disabled;
  var text = importa.textContent;

  function bifa(q) { return q.querySelector("input[type=checkbox]"); }

  function numara() {
    var ramase = 0;
    form.querySelectorAll("[data-rand]").forEach(function (rand) {
      var inclus = rand.querySelector("[data-inclus]");
      var deschise = Array.prototype.some.call(rand.querySelectorAll("[data-intrebare]"), function (q) {
        q.classList.toggle("gata", bifa(q).checked);
        return !bifa(q).checked;
      });
      // A row the server refused stays marked until one of its fields changes; then only the server can tell.
      var blocat = !!inclus && inclus.checked && (deschise || rand.hasAttribute("data-erori"));
      rand.classList.toggle("neclar", blocat);
      rand.classList.toggle("lasat", !!inclus && !inclus.checked);
      if (blocat) ramase += 1;
    });
    stare.textContent = ramase ? stare.dataset.ramase.replace("{n}", ramase) : stare.dataset.gata;
    stare.classList.toggle("warn", ramase > 0);
    stare.classList.toggle("good", ramase === 0);
    importa.disabled = nimicNou || ramase > 0;
    // The count in the button was right when the page was made; without some rows, only the server knows it.
    importa.textContent = form.querySelector("[data-rand].lasat") ? importa.dataset.scurt : text;
  }

  form.addEventListener("click", function (e) {
    var b = e.target.closest("[data-alege]");
    if (!b) return;
    var q = b.closest("[data-intrebare]");
    document.getElementById(q.dataset.camp).value = b.dataset.alege;
    bifa(q).checked = true;
    b.closest("[data-rand]").removeAttribute("data-erori");
    numara();
  });
  form.addEventListener("input", function (e) {
    if (e.target.type === "checkbox") return;
    var rand = e.target.closest("[data-rand]");
    rand.removeAttribute("data-erori");
    if (nimicNou) { nimicNou = false; text = importa.dataset.scurt; }
    rand.querySelectorAll("[data-intrebare]").forEach(function (q) {
      if (q.dataset.camp && q.dataset.camp === e.target.id) bifa(q).checked = true;
    });
    numara();
  });
  form.addEventListener("change", numara);
  numara();
})();
