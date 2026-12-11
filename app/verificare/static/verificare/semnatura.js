// Handwritten signature pad: draw with finger, stylus or mouse; sent as a PNG data URL in the
// hidden "semnatura" field of the code request form. Only the image is sent (no stroke timing).
(function () {
  "use strict";
  var MIN_PUNCTE = 12;

  function porneste(rad) {
    var pad = rad.querySelector(".semnatura-pad");
    var canvas = pad.querySelector("canvas");
    var camp = rad.querySelector("input[name=semnatura]");
    var sterge = rad.querySelector("[data-sterge]");
    var mesaj = rad.querySelector("[data-mesaj]");
    var form = rad.closest("form");
    var ctx = canvas.getContext("2d");
    var puncte = 0, desenez = false, ultim = null, mijloc = null, scara = 1;

    function dimensiune() {
      var r = canvas.getBoundingClientRect();
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      var w = Math.max(200, Math.min(1600, Math.round(r.width * dpr)));
      var h = Math.max(80, Math.min(800, Math.round(r.height * dpr)));
      if (canvas.width === w && canvas.height === h) return;
      var vechi = puncte ? canvas.toDataURL("image/png") : null;
      canvas.width = w; canvas.height = h;
      scara = w / r.width;
      ctx.lineCap = "round"; ctx.lineJoin = "round";
      ctx.strokeStyle = "#101E35"; ctx.fillStyle = "#101E35";
      if (vechi) { var img = new Image(); img.onload = function () { ctx.drawImage(img, 0, 0, w, h); }; img.src = vechi; }
    }

    function pozitie(e) {
      var r = canvas.getBoundingClientRect();
      return { x: (e.clientX - r.left) * scara, y: (e.clientY - r.top) * scara };
    }

    function grosime(e) {
      var p = e.pointerType === "pen" && e.pressure > 0 ? e.pressure : 0.5;
      return (1.6 + 2.4 * p) * scara;
    }

    canvas.addEventListener("pointerdown", function (e) {
      if (e.button > 0) return;
      e.preventDefault();
      canvas.setPointerCapture(e.pointerId);
      desenez = true; ultim = pozitie(e); mijloc = ultim;
      ctx.beginPath(); ctx.arc(ultim.x, ultim.y, grosime(e) / 2, 0, Math.PI * 2); ctx.fill();
      pad.classList.add("activ", "are-cerneala"); pad.classList.remove("eroare");
      if (mesaj) mesaj.hidden = true;
      puncte++;
    });
    canvas.addEventListener("pointermove", function (e) {
      if (!desenez) return;
      e.preventDefault();
      var evenimente = e.getCoalescedEvents ? e.getCoalescedEvents() : [e];
      if (!evenimente.length) evenimente = [e];
      evenimente.forEach(function (ev) {
        var p = pozitie(ev);
        var m = { x: (ultim.x + p.x) / 2, y: (ultim.y + p.y) / 2 };
        ctx.lineWidth = grosime(ev);
        ctx.beginPath(); ctx.moveTo(mijloc.x, mijloc.y); ctx.quadraticCurveTo(ultim.x, ultim.y, m.x, m.y); ctx.stroke();
        ultim = p; mijloc = m; puncte++;
      });
    });
    function opreste(e) {
      if (!desenez) return;
      desenez = false; pad.classList.remove("activ");
      if (ultim && mijloc) { ctx.beginPath(); ctx.moveTo(mijloc.x, mijloc.y); ctx.lineTo(ultim.x, ultim.y); ctx.stroke(); }
    }
    canvas.addEventListener("pointerup", opreste);
    canvas.addEventListener("pointercancel", opreste);
    canvas.addEventListener("pointerleave", opreste);

    if (sterge) sterge.addEventListener("click", function () {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      puncte = 0; camp.value = "";
      pad.classList.remove("are-cerneala");
    });

    form.addEventListener("submit", function (e) {
      if (puncte < MIN_PUNCTE) {
        e.preventDefault();
        pad.classList.add("eroare");
        if (mesaj) mesaj.hidden = false;
        pad.scrollIntoView({ block: "center", behavior: "smooth" });
        return;
      }
      camp.value = canvas.toDataURL("image/png");
    });

    window.addEventListener("resize", dimensiune);
    dimensiune();
    rad.classList.add("gata");
  }

  document.querySelectorAll("[data-semnatura]").forEach(porneste);
})();
