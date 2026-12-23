// The conversation with the assistant: a window over any page, or part of the assistant's page. The server renders
// every message; this only opens the window, sends, waits for the answer and puts the new content in place.
(function () {
  "use strict";
  var ch = document.querySelector("[data-ch]");
  if (!ch) return;
  var log = ch.querySelector("[data-ch-log]"), scrie = ch.querySelector("[data-ch-scrie]");
  var text = scrie.elements.text, poze = scrie.elements.poze, trimite = scrie.querySelector("button.btn-primary");
  var buton = document.querySelector("[data-ch-deschide]"), inPagina = !buton;
  var CHEIE = "asistent-deschis", ceas = null, ocupat = false, asteptate = 0;
  var ciorna = document.querySelector("form[data-cod]"), modificata = false;

  function memoreaza(v) { try { window.sessionStorage.setItem(CHEIE, v); } catch (e) { /* private mode */ } }
  function deschisa() { try { return window.sessionStorage.getItem(CHEIE) === "1"; } catch (e) { return false; } }

  // --- the window

  function deschide(focus) {
    ch.hidden = false;
    document.body.classList.add("ch-deschis");
    buton.setAttribute("aria-expanded", "true");
    memoreaza("1");
    void cere(ch.dataset.ch);
    if (focus && window.matchMedia("(pointer: fine)").matches) text.focus();  // on a phone it would raise the keyboard
  }
  function inchide() {
    ch.hidden = true;
    document.body.classList.remove("ch-deschis");
    buton.setAttribute("aria-expanded", "false");
    memoreaza("0");
    window.clearTimeout(ceas);
    buton.focus();
  }

  // --- talking to the server

  function cere(url, date) {
    window.clearTimeout(ceas);
    return window.fetch(url, {
      method: date ? "POST" : "GET", body: date, credentials: "same-origin", headers: { "X-Asistent": "1" }
    }).then(function (r) {
      if (!r.ok || r.redirected) throw new Error(r.status);  // redirected: signed out, or turned off meanwhile
      return r.text();
    }).then(function (html) {
      asteptate = 0;
      arata(html);
      return true;
    }).catch(function () {
      if (!date && stare() === "lucru" && asteptate++ < 5) programeaza(4000);  // the network can come back
      else if (!ch.querySelector("[data-ch-cazut]")) spune(ch.dataset.eroare, "error", "data-ch-cazut");
      return false;
    });
  }

  function stare() {
    var m = log.querySelector("[data-ch-stare]");
    return m ? m.dataset.chStare : "";
  }
  function programeaza(ms) {
    ceas = window.setTimeout(function () { void cere(ch.dataset.ch); }, ms);
  }

  function arata(html) {
    var inainte = stare(), ales = alese();
    var vechi = log.querySelector("[data-ch-ultimul]");
    var ultimul = vechi ? vechi.dataset.chUltimul : "";
    log.innerHTML = html;  // rendered and escaped by the server
    var nou = log.querySelector("[data-ch-ultimul]");
    if (!nou || nou.dataset.chUltimul !== ultimul || stare() !== inainte) jos();
    if (nou && nou.dataset.chUltimul === ultimul) marcheaza(ales);
    trimite.disabled = stare() === "lucru";
    if (stare() === "lucru") programeaza(1500);
    else if (inainte === "lucru") terminat();
  }
  function jos() {
    // The start of a long answer matters more than its end.
    var m = log.querySelectorAll(".ch-m"), u = m[m.length - 1];
    if (m.length === 1 && u.classList.contains("as")) { log.scrollTop = 0; return; }
    if (u && u.classList.contains("as") && u.offsetHeight > log.clientHeight) log.scrollTop = u.offsetTop - 12;
    else log.scrollTop = log.scrollHeight;
  }
  function spune(mesaj, clasa, semn) {
    var p = document.createElement("p");
    p.className = clasa;
    p.textContent = mesaj;
    if (semn) p.setAttribute(semn, "");
    log.appendChild(p);
    jos();
    return p;
  }

  // The draft open in the page is the one that changed: show it, but never over what was just typed there.
  function terminat() {
    var carti = log.querySelectorAll("[data-ch-ciorna]"), ultima = carti[carti.length - 1];
    var m = log.querySelectorAll(".ch-m.as");
    if (!ciorna || !ultima || !m[m.length - 1].contains(ultima) || ultima.dataset.chCiorna !== ciorna.dataset.cod) return;
    if (!modificata) { window.location.reload(); return; }
    var b = document.createElement("button");
    b.type = "button";
    b.className = "btn btn-outline btn-sm";
    b.textContent = ch.dataset.arata;
    b.addEventListener("click", function () { window.location.reload(); });
    var p = spune(ch.dataset.schimbata + " ", "info-box");
    p.appendChild(b);
  }

  // Keep the president's edits in the draft before the assistant works on it.
  function pastreazaCiorna() {
    if (!ciorna || !modificata) return Promise.resolve();
    var date = new FormData(ciorna);
    ciorna.querySelectorAll("input[type=file]").forEach(function (f) { date.delete(f.name); });
    date.set("actiune", "pastreaza");
    modificata = false;
    return window.fetch(window.location.href, { method: "POST", body: date, credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.text();
      })
      .then(function (html) {
        var noua = new DOMParser().parseFromString(html, "text/html").querySelector("form[data-cod] [name=versiune]");
        if (noua) ciorna.elements.versiune.value = noua.value;
      }).catch(function (e) { modificata = true; throw e; });
  }

  function trimiteMesaj() {
    if (ocupat || stare() === "lucru" || (!text.value.trim() && !(poze && poze.files.length))) return;
    var date = new FormData(scrie);
    ocupat = trimite.disabled = true;
    spune(ch.dataset.asteapta, "ch-fapt");
    void pastreazaCiorna().then(function () { return cere(scrie.action, date); }).then(function (mers) {
      if (mers && !log.querySelector("[data-ch-gresit]")) {  // otherwise keep what was written
        text.value = "";
        if (poze) poze.value = "";
        alegePoze();
        creste();
      }
    }).catch(function () { spune(ch.dataset.eroare, "error"); }).then(function () {
      ocupat = false;
      trimite.disabled = stare() === "lucru";
    });
  }

  // --- what is typed or tapped

  function alese() {
    return Array.prototype.map.call(log.querySelectorAll("[data-ch-adauga][aria-pressed=true]"), function (b) {
      return b.dataset.chAdauga;
    });
  }
  function marcheaza(lista) {
    log.querySelectorAll("[data-ch-adauga]").forEach(function (b) {
      if (lista.includes(b.dataset.chAdauga)) apasa(b, true);
    });
  }
  function apasa(b, da) {
    if (!b.dataset.eticheta) b.dataset.eticheta = b.textContent;
    b.setAttribute("aria-pressed", da ? "true" : "false");
    b.textContent = da ? b.dataset.ales : b.dataset.eticheta;
  }
  function linii() {
    return text.value.split("\n").filter(function (x) { return x.trim(); });
  }
  function creste() {
    text.style.height = "auto";
    text.style.height = Math.min(text.scrollHeight + 2, 140) + "px";
  }
  function alegePoze() {
    var n = poze ? poze.files.length : 0, p = ch.querySelector("[data-ch-poze]");
    p.hidden = !n;
    p.querySelector("span").textContent = n === 1 ? ch.dataset.poze1 : ch.dataset.pozeN.replace("{n}", n);
  }

  ch.addEventListener("click", function (e) {
    // The draft needs the page; the window stays open only where both fit side by side.
    if (e.target.closest("[data-ch-ciorna] a") && !window.matchMedia("(min-width: 1400px)").matches) memoreaza("0");
    var b = e.target.closest("button");
    if (!b) return;
    if (b.hasAttribute("data-ch-inchide")) inchide();
    else if (b.hasAttribute("data-ch-fara-poze")) { poze.value = ""; alegePoze(); }
    else if (b.dataset.chSpune) {
      text.value = linii().concat(b.dataset.chSpune).join("\n");
      trimiteMesaj();
    } else if (b.dataset.chAdauga) {  // several can be picked, then sent together
      var da = b.getAttribute("aria-pressed") !== "true";
      apasa(b, da);
      text.value = linii().filter(function (x) { return x !== b.dataset.chAdauga; })
        .concat(da ? b.dataset.chAdauga : []).join("\n");
      creste();
    }
  });
  ch.addEventListener("submit", function (e) {
    var f = e.target;
    e.preventDefault();
    if (f === scrie) trimiteMesaj();
    else if (f.hasAttribute("data-ch-noua")) {
      if (!log.querySelector(".ch-m.eu") || window.confirm(f.dataset.intreaba)) void cere(f.action, new FormData(f));
    } else void cere(f.action, new FormData(f));
  });
  text.addEventListener("input", creste);
  text.addEventListener("keydown", function (e) {
    // Enter sends with a keyboard; on a phone it makes a new line, and the button sends.
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && window.matchMedia("(pointer: fine)").matches) {
      e.preventDefault();
      trimiteMesaj();
    }
  });
  if (poze) poze.addEventListener("change", alegePoze);
  if (ciorna) {
    ["input", "change"].forEach(function (ev) { ciorna.addEventListener(ev, function () { modificata = true; }); });
    ciorna.addEventListener("click", function (e) { if (e.target.closest("[data-alege]")) modificata = true; });
  }

  if (inPagina) {
    jos();
    trimite.disabled = stare() === "lucru";
    if (stare() === "lucru") programeaza(1500);
    return;
  }
  buton.addEventListener("click", function () { if (ch.hidden) deschide(true); else inchide(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !ch.hidden && ch.contains(document.activeElement)) inchide(); });
  // Kept open from page to page, except on a phone, where it covers the page it sends to.
  if (deschisa() && window.matchMedia("(min-width: 960px)").matches) deschide(false);
})();
