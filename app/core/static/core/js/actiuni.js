// Small page behaviours declared with data attributes, so templates need no inline JavaScript
// and the Content-Security-Policy can forbid inline scripts (see core/middleware.py).
//   <form data-confirm="Question?">      asks before submitting
//   <button data-confirm="Question?">    asks before this button submits its form
//   <button data-print>                  opens the print dialog
//   <select data-autosubmit>             submits its form when the choice changes
//   <a href="#" data-back>               goes back in the browser history
//   <div data-reincarca="4">             reloads the page after that many seconds (work in progress)
(function () {
  "use strict";
  document.addEventListener("submit", function (e) {
    var form = e.target;
    var btn = e.submitter;
    var q = (btn && btn.getAttribute("data-confirm")) || form.getAttribute("data-confirm");
    if (q && !window.confirm(q)) e.preventDefault();
  }, true);
  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-print], [data-back]");
    if (!t) return;
    e.preventDefault();
    if (t.hasAttribute("data-print")) window.print();
    else window.history.back();
  });
  document.addEventListener("change", function (e) {
    if (e.target.matches("select[data-autosubmit]") && e.target.form) e.target.form.submit();
  });
  document.addEventListener("DOMContentLoaded", function () {
    var t = document.querySelector("[data-reincarca]");
    if (t) window.setTimeout(function () { window.location.reload(); }, Number(t.getAttribute("data-reincarca")) * 1000);
  });
})();
