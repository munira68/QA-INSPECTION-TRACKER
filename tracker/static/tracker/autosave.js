/* QA Tracker: keeps people's work safe.
 *
 *  1. BROWSER BACKUP   every change in a form is copied to this device at once (localStorage).
 *  2. BACKGROUND SAVE  forms marked data-autosave="server" are sent to the server every 30 seconds, and when the
 *                      Save button is pressed, without leaving the page ("Saving... Saved").
 *  3. RESTORE          if a backup differs from what the server shows, the user is offered to restore it.
 *  4. PLAIN ERRORS     when something fails the message says what happened in simple words, the typing stays
 *                      where it is, and a "Try again" button is shown. Nothing the user typed is ever thrown away.
 *  5. INSTANT FEEDBACK recommendation status and lesson deletion update the screen first and finish in the
 *                      background; if the server refuses, the screen goes back and says why.
 *
 * Without JavaScript every form still works as an ordinary form.
 */
(function () {
  "use strict";

  var EVERY_MS = 30000;
  var PREFIX = "qa-draft:";
  var userId = document.body.getAttribute("data-user") || "0";

  // ------------------------------------------------------------------ small helpers
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  function safe(fn) { try { return fn(); } catch (e) { return null; } }       // storage can be blocked
  function now() { var d = new Date(); return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); }

  // ------------------------------------------------------------------ plain-language messages
  var WORDS = {
    network: "There is no internet connection right now. Your changes are kept on this device and will be sent when the connection returns.",
    session: "You have been signed out. Open the sign-in page in a new tab, sign in, then come back here and press Try again. Your typing is kept.",
    forbidden: "You can no longer change this form. It may have been submitted, or your access may have changed. Your typing is kept on this device.",
    missing: "This form could not be found. It may have been deleted. Your typing is kept on this device.",
    server: "Something went wrong on the server. Your work is kept on this device. Please try again in a moment.",
    unknown: "The change could not be saved. Your work is kept on this device."
  };

  // ------------------------------------------------------------------ the status pill (bottom right)
  var pill, pillText, pillBtns;
  function ensurePill() {
    if (pill) return;
    pill = el("div", "qa-status");
    pill.setAttribute("role", "status");
    pill.setAttribute("aria-live", "polite");
    pillText = el("span", "qa-status-text");
    pillBtns = el("span", "qa-status-actions");
    pill.appendChild(pillText); pill.appendChild(pillBtns);
    document.body.appendChild(pill);
  }
  function setStatus(kind, text, buttons, details) {
    ensurePill();
    pill.className = "qa-status qa-" + kind;
    pillText.textContent = text;
    if (details && details.length) {
      var ul = el("ul", "qa-problems");
      details.forEach(function (d) { ul.appendChild(el("li", "", d)); });
      pillText.appendChild(ul);
    }
    pillBtns.innerHTML = "";
    (buttons || []).forEach(function (b) {
      var node;
      if (b.href) { node = el("a", "btn btn-sm btn-light", b.label); node.href = b.href; node.target = "_blank"; node.rel = "noopener"; }
      else { node = el("button", "btn btn-sm btn-light", b.label); node.type = "button"; node.addEventListener("click", b.run); }
      pillBtns.appendChild(node);
    });
    pill.style.display = "flex";
    clearTimeout(setStatus.t);
    if (kind === "saved") { setStatus.t = setTimeout(function () { pill.style.display = "none"; }, buttons && buttons.length ? 5000 : 4000); }
  }
  function toast(kind, text, buttons) { setStatus(kind, text, buttons); }

  // ------------------------------------------------------------------ browser backup
  function snapshot(form) {
    var out = {};
    Array.prototype.forEach.call(form.elements, function (f) {
      if (!f.name || f.disabled) return;
      if (/^(csrfmiddlewaretoken|autosave|manual|ajax)$/.test(f.name)) return;
      var t = f.type;
      if (t === "submit" || t === "button" || t === "file" || t === "password" || t === "reset") return;
      if ((t === "radio" || t === "checkbox") && !f.checked) return;
      if (t === "select-multiple") { out[f.name] = Array.prototype.filter.call(f.options, function (o) { return o.selected; }).map(function (o) { return o.value; }); return; }
      (out[f.name] = out[f.name] || []).push(f.value);
    });
    return out;
  }
  function same(a, b) { return JSON.stringify(a, Object.keys(a).sort()) === JSON.stringify(b, Object.keys(b).sort()); }
  function applySnapshot(form, snap) {
    Array.prototype.forEach.call(form.elements, function (f) {
      if (!f.name || !(f.name in snap) && !/^(radio|checkbox)$/.test(f.type)) return;
      var vals = snap[f.name] || [];
      if (f.type === "radio" || f.type === "checkbox") f.checked = vals.indexOf(f.value) !== -1;
      else if (f.type === "select-multiple") Array.prototype.forEach.call(f.options, function (o) { o.selected = vals.indexOf(o.value) !== -1; });
      else if (vals.length) f.value = vals[0];
    });
    form.dispatchEvent(new Event("change", { bubbles: true }));
    form.dispatchEvent(new Event("input", { bubbles: true }));
  }

  // ------------------------------------------------------------------ one form
  function watch(form) {
    var mode = form.getAttribute("data-autosave");          // "server" or "local"
    var key = PREFIX + userId + ":" + location.pathname;
    var dirty = false, version = 0, inFlight = false, timer = null, backupTimer = null;

    function writeBackup() { safe(function () { localStorage.setItem(key, JSON.stringify({ t: Date.now(), v: snapshot(form) })); }); }
    function clearBackup() { safe(function () { localStorage.removeItem(key); }); }

    // offer to restore typing that never reached the server
    var stored = safe(function () { return JSON.parse(localStorage.getItem(key) || "null"); });
    if (stored && stored.v) {
      if (same(stored.v, snapshot(form))) clearBackup();            // already saved: nothing to offer
      else {
        var bar = el("div", "alert alert-warning d-flex flex-wrap align-items-center gap-2 qa-restore");
        bar.appendChild(el("span", "", "Changes you typed on " + new Date(stored.t).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) +
                           " were not saved to the server."));
        var yes = el("button", "btn btn-sm btn-primary", "Restore my changes"); yes.type = "button";
        var no = el("button", "btn btn-sm btn-outline-secondary", "Discard them"); no.type = "button";
        yes.addEventListener("click", function () { applySnapshot(form, stored.v); bar.remove(); markDirty(); });
        no.addEventListener("click", function () { clearBackup(); bar.remove(); });
        bar.appendChild(yes); bar.appendChild(no);
        form.parentNode.insertBefore(bar, form);
      }
    }

    function markDirty() {
      dirty = true; version += 1;
      clearTimeout(backupTimer); backupTimer = setTimeout(writeBackup, 400);
    }
    form.addEventListener("input", markDirty);
    form.addEventListener("change", markDirty);

    // ---- sending to the server
    function problem(kind, extra, details) {
      setStatus("error", (extra || WORDS[kind] || WORDS.unknown), [
        { label: "Try again", run: function () { send(false); } }
      ].concat(kind === "session" ? [{ label: "Open sign-in page", href: "/login/" }] : []), details);
    }
    function send(manual) {
      if (inFlight) return;
      inFlight = true;
      var sentVersion = version;
      writeBackup();                                                  // the typing is safe on this device first
      setStatus("saving", "Saving...");
      var data = new FormData(form);
      data.append("autosave", "1");
      if (manual) data.append("manual", "1");
      fetch(form.getAttribute("action") || location.href, {
        method: "POST", body: data, credentials: "same-origin",
        headers: { "X-Requested-With": "fetch", "Accept": "application/json" }
      }).then(function (resp) {
        inFlight = false;
        var type = resp.headers.get("Content-Type") || "";
        if (resp.redirected && /\/login\//.test(resp.url)) return problem("session");
        if (resp.headers.get("X-QA-Reason") === "session") return problem("session");
        if (type.indexOf("application/json") === -1) {
          if (resp.status === 403) return problem("forbidden");
          if (resp.status === 404) return problem("missing");
          return problem(resp.status >= 500 ? "server" : "unknown");
        }
        return resp.json().then(function (body) {
          if (resp.ok && body.ok) {
            if (version === sentVersion) { dirty = false; clearBackup(); } else { writeBackup(); }   // typed more meanwhile
            setStatus("saved", "All changes saved at " + body.saved_at + ".", null, body.warnings);
          } else {
            problem("unknown", (body.message || WORDS.unknown) + " Your typing is kept on this device.", body.problems);
          }
        });
      }).catch(function () {
        inFlight = false;
        problem("network");
      });
    }

    if (mode === "server") {
      timer = setInterval(function () { if (dirty && !inFlight && navigator.onLine !== false) send(false); }, EVERY_MS);
      window.addEventListener("online", function () { if (dirty) send(false); });
      Array.prototype.forEach.call(form.querySelectorAll("button[name=save]"), function (b) {
        b.addEventListener("click", function (e) { e.preventDefault(); send(true); });
      });
    }
    window.addEventListener("beforeunload", function (e) {
      if (dirty) { e.preventDefault(); e.returnValue = ""; }          // browser asks "leave the page?"
    });
    form.addEventListener("submit", function (e) {                    // a normal Save/Submit press goes to the server itself
      if (e.defaultPrevented) return;
      dirty = false;                                                  // so the browser does not warn while leaving
    });
  }

  // ------------------------------------------------------------------ instant feedback: recommendation status
  function optimisticStatus(form) {
    var badge = document.getElementById("rec-status");
    var body = document.getElementById("history-body");
    var select = form.querySelector("select");
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var old = badge.innerHTML, button = form.querySelector("button");
      var label = select.options[select.selectedIndex].text;
      badge.textContent = label;                                       // 1. the screen changes at once
      button.disabled = true; button.textContent = "Updating...";
      var data = new FormData(form); data.append("ajax", "1");
      function undo(text, details) {                                   // 3. if the server says no, go back
        badge.innerHTML = old; button.disabled = false; button.textContent = "Save update";
        setStatus("error", text, [{ label: "Try again", run: function () { form.requestSubmit(); } }], details);
      }
      fetch(form.getAttribute("action") || location.href, { method: "POST", body: data, credentials: "same-origin",
        headers: { "X-Requested-With": "fetch", "Accept": "application/json" } })
        .then(function (resp) {                                        // 2. the server finishes the job
          if (resp.redirected && /\/login\//.test(resp.url)) return undo(WORDS.session);
          if ((resp.headers.get("Content-Type") || "").indexOf("json") === -1)
            return undo(resp.status === 403 ? "You are not allowed to make this change now." : WORDS.server);
          return resp.json().then(function (d) {
            if (!resp.ok || !d.ok) return undo((d.message || WORDS.unknown), d.problems);
            badge.textContent = d.status;
            select.innerHTML = "";
            d.choices.forEach(function (c) { var o = el("option", "", c[1]); o.value = c[0]; select.appendChild(o); });
            if (!d.choices.length) form.closest(".card").style.display = "none";
            var tr = el("tr"); [d.when, d.by, "-> " + d.status, form.querySelector("textarea").value, ""].forEach(function (t) { tr.appendChild(el("td", "", t)); });
            var empty = body.querySelector("td[colspan]"); if (empty) empty.parentNode.remove();
            body.insertBefore(tr, body.firstChild);
            form.reset(); button.disabled = false; button.textContent = "Save update";
            setStatus("saved", "Status updated to " + d.status + ".");
          });
        }).catch(function () { undo(WORDS.network); });
    });
  }

  // ------------------------------------------------------------------ instant feedback: deleting a lesson
  // The row disappears at once and an Undo button waits for a few seconds. Only then is the server told. If the
  // person closes the page during those seconds the deletion is still sent (sendBeacon), because they chose it.
  function optimisticDelete(form) {
    var UNDO_MS = 4500;
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var row = form.closest("tr"), cancelled = false, sent = false, timer;
      function data() { var d = new FormData(form); d.append("ajax", "1"); return d; }
      function back() { row.style.display = ""; }
      function send() {
        if (sent || cancelled) return;
        sent = true;
        fetch(form.action, { method: "POST", body: data(), credentials: "same-origin",
          headers: { "X-Requested-With": "fetch", "Accept": "application/json" } })
          .then(function (resp) {
            if (resp.redirected && /\/login\//.test(resp.url)) return fail(WORDS.session);
            if (!resp.ok) return fail(resp.status === 403 ? "You are not allowed to delete this lesson now. It may have been submitted." : WORDS.server);
            row.remove(); setStatus("saved", "Lesson observation deleted.");
          }).catch(function () { fail(WORDS.network); });
      }
      function fail(text) {                                           // the server did not do it: show the row again
        sent = false; back();
        setStatus("error", text, [{ label: "Try again", run: function () { row.style.display = "none"; send(); } }]);
      }
      row.style.display = "none";                                      // 1. gone at once
      setStatus("saved", "Lesson observation deleted.", [{ label: "Undo", run: function () {
        cancelled = true; clearTimeout(timer); back(); setStatus("saved", "Deletion cancelled. The lesson is back.");
      } }]);
      timer = setTimeout(send, UNDO_MS);                               // 2. the server is told after the Undo window
      window.addEventListener("pagehide", function () {
        if (!cancelled && !sent) { sent = true; if (navigator.sendBeacon) navigator.sendBeacon(form.action, data()); }
      });
    });
  }

  // ------------------------------------------------------------------ start
  document.addEventListener("DOMContentLoaded", function () {
    Array.prototype.forEach.call(document.querySelectorAll("form[data-autosave]"), watch);
    var s = document.querySelector("form[data-optimistic=status]"); if (s) optimisticStatus(s);
    Array.prototype.forEach.call(document.querySelectorAll("form[data-optimistic=delete]"), optimisticDelete);
    Array.prototype.forEach.call(document.querySelectorAll("form[data-clear-drafts]"), function (f) {   // log out: leave nothing behind
      f.addEventListener("submit", function () {
        safe(function () { Object.keys(localStorage).forEach(function (k) { if (k.indexOf(PREFIX) === 0) localStorage.removeItem(k); }); });
      });
    });
    window.addEventListener("offline", function () { setStatus("error", WORDS.network); });
  });
})();
