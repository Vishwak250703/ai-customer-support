/*!
 * Support chat widget. No dependencies, no cookies, no build step.
 *
 *   <script src="https://YOUR-HOST/widget.js" async></script>
 *
 * Optional attributes:
 *   data-lang="auto|de|en"      auto uses <html lang>, then the browser
 *   data-accent="#7A1F4B"       overrides the shop colour
 *   data-position="right|left"
 *   data-privacy-url="/datenschutz"
 *
 * Runs in a shadow root, so the website's CSS and the widget can't break each other.
 * Page API: SupportWidget.open(), SupportWidget.ask("text"), SupportWidget.setLang("en")
 */
(function () {
  "use strict";
  var script = document.currentScript;
  if (!script || window.SupportWidget) return;
  var HOST = new URL(script.src).origin;
  var API = HOST + "/api/v1/chat";
  var KEY = "support-widget:" + HOST;

  var T = {
    de: {
      open: "Chat öffnen", close: "Chat schließen", title: "KI-Assistent", placeholder: "Nachricht schreiben",
      send: "Senden", reset: "Neuer Chat", other: "English",
      ai: "Du schreibst mit einer KI. Bitte sende keine Passwörter oder Zahlungsdaten.", privacy: "Datenschutz",
      helpful: "Hat das geholfen?", yes: "Ja", no: "Nein", thanks: "Danke für die Rückmeldung.",
      human: "Mit einem Menschen sprechen", source: "Quelle: ", order: "Bestellung ",
      email: "Deine E-Mail-Adresse", emailSend: "Antwort anfordern", emailBad: "Bitte prüfe die E-Mail-Adresse.",
      busy: "Gerade kommen zu viele Nachrichten. Warte bitte eine Minute und sende sie dann noch einmal.",
      failed: "Die Nachricht kam nicht an. Prüfe deine Verbindung.", retry: "Noch einmal senden", typing: "Antwort wird geschrieben"
    },
    en: {
      open: "Open chat", close: "Close chat", title: "AI assistant", placeholder: "Write a message",
      send: "Send", reset: "New chat", other: "Deutsch",
      ai: "You're chatting with an AI. Please don't send passwords or payment details.", privacy: "Privacy",
      helpful: "Did this help?", yes: "Yes", no: "No", thanks: "Thanks for your feedback.",
      human: "Talk to a human", source: "Source: ", order: "Order ",
      email: "Your email address", emailSend: "Request a reply", emailBad: "Please check the email address.",
      busy: "Too many messages at the moment. Please wait a minute, then send it again.",
      failed: "Your message didn't get through. Check your connection.", retry: "Send again", typing: "Writing an answer"
    }
  };

  var store = {
    read: function () { try { return JSON.parse(sessionStorage.getItem(KEY)) || {}; } catch (e) { return {}; } },
    write: function (v) { try { sessionStorage.setItem(KEY, JSON.stringify(v)); } catch (e) { /* private mode */ } }
  };
  var saved = store.read();
  var config = null, lang = "de", busy = false, session = saved.session || null, isOpen = false;
  var $ = {};

  // ── Small helpers ─────────────────────────────────────────────────────────
  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;       // never innerHTML: answers and questions are untrusted
    return node;
  }
  function button(cls, text, onClick) {
    var b = el("button", cls, text);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  }
  function icon(path) {
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    var p = document.createElementNS("http://www.w3.org/2000/svg", "path");
    p.setAttribute("d", path);
    svg.appendChild(p);
    return svg;
  }
  function post(path, body) {
    return fetch(API + path, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {})
    });
  }
  function remember() { store.write({ session: session, lang: lang, open: isOpen }); }
  function pickLang() {
    var wanted = script.dataset.lang;
    if (saved.lang) return saved.lang;
    if (wanted === "de" || wanted === "en") return wanted;
    var page = (document.documentElement.lang || navigator.language || "").slice(0, 2).toLowerCase();
    return page === "de" ? "de" : page ? "en" : config.default_language;
  }
  function readableOn(hex) {
    var n = parseInt(hex.slice(1), 16);
    var lum = [n >> 16, (n >> 8) & 255, n & 255].map(function (c) {
      c /= 255;
      return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * lum[0] + 0.7152 * lum[1] + 0.0722 * lum[2] > 0.36 ? "#16211b" : "#ffffff";
  }

  var CSS = [
    ":host{all:initial}*{box-sizing:border-box}",
    ".root{--ink:#17211c;--muted:#5a665f;--line:#d9dfdb;--soft:#f1f4f2;font:15px/1.5 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;color:var(--ink)}",
    "button,input,textarea{font:inherit;color:inherit}button{cursor:pointer}",
    ":focus-visible{outline:3px solid var(--accent);outline-offset:2px}",
    ".launch{position:fixed;bottom:20px;z-index:2147483000;width:60px;height:60px;border:0;border-radius:50%;background:var(--accent);color:var(--on);display:grid;place-items:center;box-shadow:0 6px 20px rgba(23,33,28,.28)}",
    ".launch svg{width:28px;height:28px;fill:currentColor}",
    ".right .launch{right:20px}.left .launch{left:20px}",
    ".panel{position:fixed;bottom:20px;z-index:2147483001;width:384px;height:min(640px,calc(100vh - 40px));background:#fff;border-radius:14px;box-shadow:0 18px 60px rgba(23,33,28,.32);display:flex;flex-direction:column;overflow:hidden}",
    ".right .panel{right:20px}.left .panel{left:20px}[hidden]{display:none!important}",
    ".head{background:var(--accent);color:var(--on);padding:14px 10px 14px 18px;display:flex;align-items:center;gap:2px}",
    ".head div{flex:1;min-width:0}.head b{display:block;font-size:16px;line-height:1.25}.head span{font-size:13px;opacity:.88}",
    ".head button{background:none;border:0;color:inherit;border-radius:8px;min-height:40px;padding:0 10px;font-size:13px}",
    ".head button:hover{background:rgba(255,255,255,.16)}.head :focus-visible{outline-color:var(--on)}",
    ".head svg{width:20px;height:20px;fill:currentColor;display:block}",
    ".log{flex:1;overflow-y:auto;padding:16px 16px 8px;display:flex;flex-direction:column;gap:10px;overscroll-behavior:contain}",
    ".msg{max-width:88%;padding:9px 13px;border-radius:14px;white-space:pre-wrap;overflow-wrap:anywhere}",
    ".bot{align-self:flex-start;background:var(--soft);border-bottom-left-radius:4px}",
    ".me{align-self:flex-end;background:var(--accent);color:var(--on);border-bottom-right-radius:4px}",
    ".msg a{color:inherit}.note{font-size:13px;color:var(--muted);align-self:flex-start}",
    ".under{align-self:flex-start;margin-top:-6px;font-size:13px;color:var(--muted);display:flex;flex-wrap:wrap;gap:2px 10px;align-items:center;padding-left:4px}",
    ".under button{background:none;border:0;padding:3px 4px;text-decoration:underline;text-underline-offset:3px}",
    ".chips{display:flex;flex-wrap:wrap;gap:8px;align-self:flex-start}",
    ".chips button{background:#fff;border:1.5px solid var(--accent);border-radius:18px;padding:6px 13px;font-size:14px;text-align:left}",
    ".chips button:hover{background:var(--soft)}",
    ".form{align-self:stretch;border:1.5px solid var(--line);border-radius:12px;padding:12px;display:grid;gap:8px}",
    ".form label{font-size:14px;font-weight:600}.form input{border:1.5px solid #8a958f;border-radius:8px;padding:9px 10px;width:100%;font-size:16px;background:#fff}",
    ".solid{background:var(--accent);color:var(--on);border:0;border-radius:8px;padding:10px 14px;font-weight:600}",
    ".err{color:#a3211b;font-size:13px}",
    ".dots{display:inline-flex;gap:5px;padding:4px 0}.dots i{width:7px;height:7px;border-radius:50%;background:var(--muted);animation:b 1.2s infinite}",
    ".dots i:nth-child(2){animation-delay:.15s}.dots i:nth-child(3){animation-delay:.3s}@keyframes b{0%,60%,100%{opacity:.3}30%{opacity:1}}",
    ".write{border-top:1px solid var(--line);padding:10px 12px 4px;display:flex;gap:8px;align-items:flex-end}",
    ".write textarea{flex:1;resize:none;border:1.5px solid #8a958f;border-radius:10px;padding:9px 12px;max-height:120px;font-size:16px;line-height:1.4;background:#fff}",
    ".write textarea:focus-visible{outline-width:2px;outline-offset:0}",
    ".write button{width:44px;height:44px;border:0;border-radius:10px;background:var(--accent);color:var(--on);display:grid;place-items:center;flex:none}",
    ".write button[disabled]{opacity:.45;cursor:default}.write svg{width:20px;height:20px;fill:currentColor}",
    ".foot{padding:2px 14px 10px;font-size:12px;line-height:1.4;color:var(--muted)}.foot a{color:inherit}",
    ".sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}",
    "@media (max-width:480px){.panel{inset:0!important;width:100%;height:100%;height:100dvh;border-radius:0}}",
    "@media (prefers-reduced-motion:reduce){.dots i{animation:none;opacity:.6}}"
  ].join("");

  // ── Build ─────────────────────────────────────────────────────────────────
  function build() {
    var host = el("div");
    host.id = "support-widget";
    var shadow = host.attachShadow({ mode: "open" });
    var style = el("style");
    style.textContent = CSS;
    $.root = el("div", "root " + (script.dataset.position === "left" ? "left" : "right"));
    var accent = /^#[0-9a-f]{6}$/i.test(script.dataset.accent || "") ? script.dataset.accent : config.accent;
    $.root.style.setProperty("--accent", accent);
    $.root.style.setProperty("--on", readableOn(accent));

    $.launch = button("launch", null, open);
    $.launch.appendChild(icon("M4 3h16a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2h-8l-5 4v-4H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"));

    $.panel = el("section", "panel");
    $.panel.setAttribute("role", "dialog");
    $.panel.hidden = true;
    var head = el("header", "head"), names = el("div");
    names.appendChild(el("b", "", config.name));
    $.subtitle = names.appendChild(el("span"));
    $.lang = button("", "", function () { setLang(lang === "de" ? "en" : "de"); });
    $.reset = button("", null, reset);
    $.reset.appendChild(icon("M12 5V1L7 6l5 5V7a5 5 0 1 1-5 5H5a7 7 0 1 0 7-7z"));
    $.close = button("", null, close);
    $.close.appendChild(icon("M18.3 5.7 12 12l6.3 6.3-1.4 1.4L10.6 13.4 4.3 19.7l-1.4-1.4L9.2 12 2.9 5.7l1.4-1.4 6.3 6.3 6.3-6.3z"));
    [names, $.lang, $.reset, $.close].forEach(function (n) { head.appendChild(n); });

    $.log = el("div", "log");
    $.log.setAttribute("role", "log");
    $.log.setAttribute("aria-live", "polite");
    $.log.tabIndex = 0;

    var write = el("form", "write");
    $.input = el("textarea");
    $.input.rows = 1;
    $.input.maxLength = config.max_chars;
    $.input.addEventListener("input", grow);
    $.input.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); }
    });
    $.send = el("button");
    $.send.type = "submit";
    $.send.appendChild(icon("M3 20.5v-6.8L13 12 3 10.3V3.5L22 12z"));
    write.addEventListener("submit", function (e) { e.preventDefault(); submit(); });
    write.appendChild($.input);
    write.appendChild($.send);
    $.foot = el("div", "foot");

    [head, $.log, write, $.foot].forEach(function (n) { $.panel.appendChild(n); });
    $.panel.addEventListener("keydown", function (e) { if (e.key === "Escape") close(); });
    $.root.appendChild($.launch);
    $.root.appendChild($.panel);
    shadow.appendChild(style);
    shadow.appendChild($.root);
    document.body.appendChild(host);
    labels();
  }

  function labels() {
    var t = T[lang];
    $.root.lang = lang;
    $.launch.setAttribute("aria-label", t.open);
    $.panel.setAttribute("aria-label", config.name + " " + t.title);
    $.subtitle.textContent = t.title;
    $.lang.textContent = t.other;
    $.lang.lang = lang === "de" ? "en" : "de";
    $.reset.setAttribute("aria-label", t.reset);
    $.reset.title = t.reset;
    $.close.setAttribute("aria-label", t.close);
    $.input.placeholder = t.placeholder;
    $.input.setAttribute("aria-label", t.placeholder);
    $.send.setAttribute("aria-label", t.send);
    $.foot.textContent = t.ai + " ";
    var url = script.dataset.privacyUrl;
    if (url && /^(https?:|\/)/.test(url)) {
      var a = el("a", "", t.privacy);
      a.href = url;
      a.target = "_blank";
      a.rel = "noopener";
      $.foot.appendChild(a);
    }
  }

  function welcome() {
    $.log.textContent = "";
    bubble("bot", config.greeting[lang]);
    chips(config.suggestions[lang]);
  }

  // ── Messages ──────────────────────────────────────────────────────────────
  function scroll() { $.log.scrollTop = $.log.scrollHeight; }
  function bubble(who, text) {
    var b = el("div", "msg " + who);
    fill(b, text);
    $.log.appendChild(b);
    scroll();
    return b;
  }
  function fill(node, text) {          // plain text, with email addresses as links
    node.textContent = "";
    text.split(/([\w.+-]+@[\w-]+(?:\.[\w-]+)+)/).forEach(function (part, i) {
      if (i % 2) {
        var a = el("a", "", part);
        a.href = "mailto:" + part;
        node.appendChild(a);
      } else if (part) node.appendChild(document.createTextNode(part));
    });
  }
  function chips(list) {
    if (!list || !list.length) return;
    var row = el("div", "chips");
    list.forEach(function (text) { row.appendChild(button("", text, function () { ask(text); })); });
    $.log.appendChild(row);
    scroll();
  }
  function clearExtras() {
    $.log.querySelectorAll(".chips,.form,.retry").forEach(function (n) { n.remove(); });
  }

  function under(done) {
    var t = T[lang], row = el("div", "under");
    if (done.sources && done.sources.length) {
      var s = done.sources[0];
      row.appendChild(el("span", "", s.type === "order" ? t.order + s.title : t.source + s.title));
    }
    if (done.outcome === "answered" && done.message_id) {
      var ask4 = el("span", "", t.helpful + " ");
      [[t.yes, true], [t.no, false]].forEach(function (pair) {
        ask4.appendChild(button("", pair[0], function () {
          post("/feedback", { session_id: session, message_id: done.message_id, helpful: pair[1] }).catch(function () {});
          ask4.textContent = t.thanks;
          if (!pair[1]) chips([t.human]);
        }));
      });
      row.appendChild(ask4);
    }
    if (row.childNodes.length) $.log.appendChild(row);
  }

  function contactForm() {
    var t = T[lang], form = el("form", "form"), id = "sw-email";
    var label = el("label", "", t.email), input = el("input"), err = el("div", "err"), go = el("button", "solid", t.emailSend);
    label.htmlFor = input.id = id;
    input.type = "email";
    input.required = true;
    input.autocomplete = "email";
    err.setAttribute("role", "alert");
    form.noValidate = true;
    [label, input, err, go].forEach(function (n) { form.appendChild(n); });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      if (!input.checkValidity()) { err.textContent = t.emailBad; input.focus(); return; }
      go.disabled = true;
      post("/contact", { session_id: session, email: input.value.trim() }).then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      }).then(function (data) {
        form.remove();
        bubble("bot", data.message);
        announce({ outcome: "contact" });
      }).catch(function () { go.disabled = false; err.textContent = t.emailBad; });
    });
    $.log.appendChild(form);
    scroll();
  }

  function toggled() { window.dispatchEvent(new CustomEvent("support-widget:toggle", { detail: { open: isOpen } })); }
  function announce(detail) { window.dispatchEvent(new CustomEvent("support-widget:update", { detail: Object.assign({ session: session }, detail) })); }

  // ── Talking to the server ─────────────────────────────────────────────────
  function ensureSession() {
    if (session) return Promise.resolve();
    return post("/session").then(function (r) { return r.json(); }).then(function (d) { session = d.session_id; remember(); });
  }

  function submit() {
    var text = $.input.value.trim();
    if (!text || busy) return;
    $.input.value = "";
    grow();
    ask(text);
  }

  function ask(text) {
    if (busy) return;
    open();
    clearExtras();
    bubble("me", text);
    talk(text);
  }

  function talk(text) {
    var t = T[lang], answer = "", shown = false;
    busy = $.send.disabled = true;
    var b = bubble("bot", "");
    var dots = b.appendChild(el("span", "dots"));
    dots.appendChild(el("span", "sr", t.typing));
    for (var i = 0; i < 3; i++) dots.appendChild(el("i"));
    $.log.setAttribute("aria-busy", "true");      // screen readers read the finished answer once

    function handle(event) {
      if (event.type === "token" || event.type === "replace") {
        answer = event.type === "token" ? answer + event.text : event.text;
        shown = true;
        fill(b, answer);
        scroll();
      } else if (event.type === "done") {
        fill(b, answer.trim());
        if (event.language === "de" || event.language === "en") {
          if (event.language !== lang) { lang = event.language; labels(); }
        }
        under(event);
        if (event.handoff && event.handoff.needs_contact) contactForm();
        else chips(event.suggestions);
        remember();
        announce(event);
      } else if (event.type === "error") throw new Error("server");
    }

    ensureSession().then(function () {
      return post("/stream", { session_id: session, message: text, language: lang });
    }).then(function (res) {
      if (res.status === 429) throw new Error("busy");
      if (!res.ok || !res.body) throw new Error("http");
      var reader = res.body.getReader(), decoder = new TextDecoder(), buffer = "", finished = false;
      return (function read() {
        return reader.read().then(function (part) {
          buffer += decoder.decode(part.value || new Uint8Array(), { stream: !part.done });
          var lines = buffer.split("\n\n");
          buffer = lines.pop();
          lines.forEach(function (line) {
            if (line.indexOf("data: ") !== 0) return;
            var event = JSON.parse(line.slice(6));
            if (event.type === "done") finished = true;
            handle(event);
          });
          if (!part.done) return read();
          if (!finished) throw new Error("cut off");
        });
      })();
    }).catch(function (e) {
      if (!shown) b.remove();
      var row = el("div", "note retry", (e.message === "busy" ? t.busy : t.failed) + " ");
      row.setAttribute("role", "alert");
      var again = button("solid", t.retry, function () { clearExtras(); talk(text); });
      row.appendChild(el("br"));
      row.appendChild(again);
      $.log.appendChild(row);
      scroll();
    }).then(function () {
      busy = $.send.disabled = false;
      $.log.removeAttribute("aria-busy");
      scroll();
    });
  }

  function restore() {
    if (!session) { welcome(); return Promise.resolve(); }
    return post("/history", { session_id: session }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (data) {
      $.log.textContent = "";
      bubble("bot", config.greeting[lang]);
      data.messages.forEach(function (m) { bubble(m.role === "user" ? "me" : "bot", m.text); });
      if (data.needs_contact) contactForm();
      if (!data.messages.length) chips(config.suggestions[lang]);
      announce({ outcome: "restored" });
    }).catch(function () { session = null; remember(); welcome(); });
  }

  // ── Controls ──────────────────────────────────────────────────────────────
  function grow() { $.input.style.height = "auto"; $.input.style.height = Math.min($.input.scrollHeight + 3, 120) + "px"; }
  function open() {
    if (isOpen) return;
    isOpen = true;
    $.panel.hidden = false;
    $.launch.hidden = true;
    $.input.focus({ preventScroll: true });
    scroll();
    remember();
    toggled();
  }
  function close() {
    isOpen = false;
    $.panel.hidden = true;
    $.launch.hidden = false;
    $.launch.focus({ preventScroll: true });
    remember();
    toggled();
  }
  function reset() {
    if (busy) return;
    session = null;
    remember();
    welcome();
    $.input.focus();
    announce({ outcome: "reset" });
  }
  function setLang(next) {
    if (next === lang || !T[next]) return;
    lang = next;
    labels();
    remember();
    if (!$.log.querySelector(".me")) welcome();
  }

  var queue = [];
  window.SupportWidget = {
    open: function () { config ? open() : queue.push(open); },
    ask: function (text) { config ? ask(text) : queue.push(function () { ask(text); }); },
    setLang: function (l) { config ? setLang(l) : queue.push(function () { setLang(l); }); }
  };

  function start() {
    fetch(API + "/config").then(function (r) { return r.json(); }).then(function (c) {
      config = c;
      lang = pickLang();
      build();
      return restore();
    }).then(function () {
      if (saved.open && window.innerWidth > 480) open();
      queue.forEach(function (f) { f(); });
    }).catch(function (e) { console.warn("Support widget could not start:", e); });
  }
  if (document.body) start(); else document.addEventListener("DOMContentLoaded", start);
})();
