// Review of the assistant's other drafts. Everything also works without it, by editing the fields:
// a reading chosen for an unclear word replaces it in the text, and rows left out are dimmed.
(function () {
  "use strict";
  var form = document.querySelector("[data-ciorna]");
  if (!form) return;

  function arata() {
    form.querySelectorAll("[data-rand]").forEach(function (rand) {
      var inclus = rand.querySelector("[data-inclus]");
      rand.classList.toggle("lasat", !!inclus && !inclus.checked);
    });
    form.querySelectorAll("[data-neclar]").forEach(function (q) {
      q.hidden = document.getElementById(q.dataset.camp).value.indexOf(q.dataset.neclar) < 0;
    });
  }

  form.addEventListener("click", function (e) {
    var b = e.target.closest("[data-alege]");
    if (!b) return;
    var q = b.closest("[data-camp]");
    var camp = document.getElementById(q.dataset.camp);
    if (q.dataset.neclar) {
      camp.value = camp.value.split(q.dataset.neclar).join(b.dataset.alege);
    } else {
      camp.value = b.dataset.alege;
      q.closest("[data-rand]").querySelector("[data-inclus]").checked = true;
    }
    arata();
    camp.focus();
  });
  form.addEventListener("input", arata);
  form.addEventListener("change", arata);
  arata();
})();
