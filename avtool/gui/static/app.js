/* AV Transcriber · V2.2
   The page polls the local engine for state and sends button presses back.
   Everything goes to 127.0.0.1 (this Mac) with a per-launch secret key. */
(() => {
  "use strict";

  const TOKEN = new URLSearchParams(location.hash.slice(1)).get("t") || "";
  const MODELS = ["small", "medium", "large-v3-turbo"];
  const MODEL_NAMES = { "small": "SMALL · FAST DRAFT", "medium": "MEDIUM", "large-v3-turbo": "LARGE-V3-TURBO" };
  const STAGE_START = { extract: 0, transcribe: 0.08, write: 0.98 };
  const STAGE_SIZE = { extract: 0.08, transcribe: 0.90, write: 0.02 };
  const STAGE_SHORT = { extract: "EXTRACT", transcribe: "TRANSCRIBE", write: "WRITING" };
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  let state = null;
  let logSeq = 0;
  let selectedId = null;
  let viewer = { id: null, data: null };
  let glossaryDirty = false;
  let pollTimer = null;

  // ------------------------------------------------------------- API
  async function api(path, body) {
    const opts = { headers: { "X-AVTool-Token": TOKEN } };
    if (body !== undefined) {
      opts.method = "POST";
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    let data = {};
    try { data = await res.json(); } catch (_) { /* empty */ }
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  }

  function toast(text, bad = false) {
    const el = document.createElement("div");
    el.className = "toast" + (bad ? " bad" : "");
    el.textContent = window.AVLocale ? window.AVLocale.t(text) : text;
    $("#toasts").appendChild(el);
    setTimeout(() => el.remove(), bad ? 6000 : 3200);
  }

  const guard = (fn) => async (...args) => {
    try { await fn(...args); } catch (err) { toast(err.message, true); }
  };

  // ------------------------------------------------------------- formatting
  function hms(sec) {
    if (sec == null || !isFinite(sec)) return "--:--:--";
    sec = Math.max(0, Math.round(sec));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return [h, m, s].map((n) => String(n).padStart(2, "0")).join(":");
  }
  function stamp(sec) {
    sec = Math.floor(sec);
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return (h ? h + ":" + String(m).padStart(2, "0") : String(m)) + ":" + String(s).padStart(2, "0");
  }
  function human(sec) {
    if (!sec) return "0m";
    const m = Math.round(sec / 60);
    return m >= 60 ? `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m` : `${m}m`;
  }
  function withinFile(item) {
    if (item.status === "done") return 1;
    if (item.status !== "running") return 0;
    return (STAGE_START[item.stage] || 0) + (STAGE_SIZE[item.stage] || 0) * item.fraction;
  }

  // ------------------------------------------------------------- polling
  async function poll() {
    clearTimeout(pollTimer);
    try {
      const s = await api(`/api/state?since=${logSeq}`);
      render(s);
    } catch (err) {
      $("#now-text").textContent = "ENGINE NOT RESPONDING — RESTART THE APP";
    }
    const briefing = state && state.brief && (state.brief.job || (state.brief.pull && state.brief.pull.state === "running"));
    pollTimer = setTimeout(poll, state && (state.running || briefing) ? 500 : 1500);
  }

  // ------------------------------------------------------------- render
  function render(s) {
    if (Object.keys(pendingSettings).length) s.settings = { ...s.settings, ...pendingSettings };
    const prev = state;
    state = s;
    $("#ver").textContent = (s.version || "1.0").split(".").slice(0, 2).join(".");
    renderHeader(s);
    renderRows(s);
    renderTransport(s);
    renderSettings(s, prev);
    renderLog(s);
    renderViewerOptions(s);
    renderBrief(s, prev);
    if (prev && prev.running && !s.running) onBatchEnd(s);
    if (!prev) document.dispatchEvent(new CustomEvent("avtool:first-state", { detail: s }));
  }

  function renderHeader(s) {
    const e = s.engine || {};
    const led = $("#led-engine");
    if (!e.checked) {
      $("#engine-label").textContent = "CHECKING…";
      led.className = "led pulse on";
    } else if (e.error || !e.ffmpeg) {
      $("#engine-label").textContent = e.ffmpeg ? "NOT INSTALLED" : "FFMPEG MISSING";
      led.className = "led bad";
    } else {
      $("#engine-label").textContent = e.label || e.backend.toUpperCase();
      led.className = "led on";
    }
    // NETWORK: honest about the two moments the app goes online (Claude briefs, model download).
    const online = s.network === "online";
    const b = s.brief || {};
    $("#readout-net").classList.toggle("online", online);
    $("#led-net").className = "led " + (online ? "warn pulse" : "on");
    $("#net-label").textContent = !online ? "LOCAL ONLY"
      : (b.pull && b.pull.state === "running" ? "ONLINE · DOWNLOAD" : "ONLINE · CLAUDE");
    $("#readout-net").title = !online ? "Nothing is uploaded"
      : (b.pull && b.pull.state === "running" ? "Downloading the local brief model (one time)"
        : "Sending transcript text (not audio) to Anthropic's Claude");
    $("#model-label").textContent = (s.settings.model || "").toUpperCase();
    $("#led-model").className = "led " + (e.checked ? (e.model_ready ? "on" : "warn") : "");
    $("#led-model").parentElement.title = e.model_ready ? "Model downloaded — works offline"
      : "Model not downloaded yet: it downloads once on first Start (needs internet)";
  }

  const STATUS = {
    probing: ["CHECKING…", ""], ready: ["READY", ""], queued: ["QUEUED", ""],
    running: ["", "run"], done: ["DONE", "ok"], stopped: ["STOPPED", "warn"],
    skipped: ["SKIPPED", "warn"], failed: ["FAILED", "bad"],
  };

  function renderRows(s) {
    const box = $("#rows");
    const seen = new Set();
    s.items.forEach((item, idx) => {
      seen.add(item.id);
      let row = box.querySelector(`[data-id="${item.id}"]`);
      if (!row) {
        row = document.createElement("div");
        row.className = "row";
        row.dataset.id = item.id;
        row.setAttribute("role", "listitem");
        row.innerHTML = `
          <span class="num"></span><i class="led"></i>
          <span class="name"><b></b><small></small></span>
          <span class="dur"></span>
          <span class="mini"><i></i></span>
          <span class="status"></span>
          <span class="acts">
            <button class="icon-btn" data-act="view" title="View transcript" aria-label="View transcript">▤</button>
            <button class="icon-btn" data-act="reveal" title="Show in Finder" aria-label="Show in Finder">⌕</button>
            <button class="icon-btn" data-act="remove" title="Remove from queue" aria-label="Remove">✕</button>
          </span>`;
        if (window.AVLocale) window.AVLocale.localize(row);
        box.appendChild(row);
      }
      if (box.children[idx] !== row) box.insertBefore(row, box.children[idx]);
      row.className = "row " + item.status + (item.id === selectedId ? " selected" : "");
      row.querySelector(".num").textContent = String(idx + 1).padStart(2, "0");
      row.querySelector(".name b").textContent = item.name;
      row.querySelector(".name b").title = item.path;
      // LRM marks keep the slashes in order while the long path is trimmed from the left.
      row.querySelector(".name small").textContent = "\u200E" + item.folder + "/\u200E";
      row.querySelector(".dur").textContent = item.duration_text || "";
      row.querySelector(".mini > i").style.width = (withinFile(item) * 100).toFixed(1) + "%";
      const [label, cls] = STATUS[item.status] || [item.status.toUpperCase(), ""];
      const st = row.querySelector(".status");
      st.className = "status " + cls;
      if (item.status === "running") {
        st.textContent = `${STAGE_SHORT[item.stage] || "WORKING"} ${Math.round(item.fraction * 100)}%`;
      } else if (item.status === "done" && item.note === "no speech detected") {
        st.textContent = "DONE · NO SPEECH";
      } else if (item.status === "skipped" && /no audio|empty/i.test(item.note)) {
        st.textContent = "NO AUDIO";
      } else {
        st.textContent = label;
      }
      st.title = item.note || "";
      const led = row.querySelector(".led");
      led.className = "led " + ({ running: "on pulse", done: "ok", failed: "bad", skipped: "warn",
        stopped: "warn", ready: "on", queued: "on" }[item.status] || "");
      row.querySelector('[data-act="view"]').disabled = item.status !== "done";
      row.querySelector('[data-act="remove"]').disabled = item.status === "running" || item.status === "queued";
    });
    $$(".row", box).forEach((row) => { if (!seen.has(row.dataset.id)) row.remove(); });
    const folders = new Set(s.items.map((i) => i.folder));
    const oneFolder = folders.size === 1;
    box.classList.toggle("one-folder", oneFolder);
    $("#queue-folder").textContent = oneFolder ? "\u200E" + [...folders][0] + "/\u200E" : "";
    $("#queue-folder").title = oneFolder ? [...folders][0] : "";
    const audio = s.items.reduce((a, i) => a + (i.duration || 0), 0);
    $("#queue-meta").textContent = `${s.items.length} FILE${s.items.length === 1 ? "" : "S"} · ${human(audio)} AUDIO`;
  }

  function renderTransport(s) {
    const start = $("#btn-start"), stop = $("#btn-stop");
    start.disabled = s.running;
    start.classList.toggle("busy", s.running);
    stop.disabled = !s.running || s.stopping;
    const items = s.items;
    const running = items.find((i) => i.status === "running");
    const count = (st) => items.filter((i) => i.status === st).length;
    $("#c-done").textContent = count("done");
    $("#c-skip").textContent = count("skipped");
    $("#c-fail").textContent = count("failed");

    let fraction = 0, now;
    if (s.running) {
      fraction = s.batch.fraction || 0;
      if (s.stopping) now = "STOPPING — CLEANING UP THE CURRENT FILE…";
      else if (running) {
        const n = s.batch.total ? ` · FILE ${s.batch.index}/${s.batch.total}` : "";
        now = `${running.name}${n}`;
      } else if (s.loading) now = "LOADING THE MODEL INTO MEMORY…";
      else now = "PREPARING…";
    } else {
      const ready = items.filter((i) => ["ready", "stopped"].includes(i.status));
      if (s.last_run) {
        const c = s.last_run.counts || {};
        fraction = s.last_run.interrupted ? 0 : 1;
        now = s.last_run.interrupted ? "STOPPED — PRESS START TO CONTINUE WHERE IT LEFT OFF"
          : `FINISHED · ${c.done || 0} DONE · ${c["done-before"] || 0} ALREADY DONE · ${c.skipped || 0} SKIPPED · ${c.failed || 0} FAILED`;
        if (ready.length && !s.last_run.interrupted) now = `READY — ${ready.length} FILE${ready.length === 1 ? "" : "S"} QUEUED`;
      } else if (ready.length) {
        now = `READY — ${ready.length} FILE${ready.length === 1 ? "" : "S"} · ${human(s.queued_audio)} OF AUDIO · PRESS START`;
      } else if (items.length) {
        now = items.some((i) => i.status === "probing") ? "CHECKING FILES…" : "NOTHING NEW TO TRANSCRIBE";
      } else {
        now = "IDLE — ADD FILES TO BEGIN";
      }
    }
    $("#now-text").textContent = now;
    // Help › Privacy & updates: only show link buttons the app has an address for.
    for (const b of document.querySelectorAll("[data-link]")) b.hidden = !(s.links || []).includes(b.dataset.link);
    $("#lcd-pct").textContent = String(Math.round(fraction * 100)).padStart(3, "0") + "%";
    // TIME LEFT: a live estimate once the speed is known; until then the dashes pulse.
    const eta = $("#lcd-eta"), estimating = s.running && s.batch.eta == null;
    eta.textContent = s.running && s.batch.eta != null ? hms(s.batch.eta) : "--:--:--";
    eta.classList.toggle("calc", estimating);
    eta.parentElement.title = estimating
      ? "Estimating… the time left appears a few seconds into transcribing"
      : s.running ? "Estimated time until the whole batch is finished" : "";

    const meter = $("#meter");
    if (!meter.children.length) for (let i = 0; i < 48; i++) meter.appendChild(document.createElement("i"));
    const lit = Math.round(fraction * 48);
    [...meter.children].forEach((seg, i) => {
      seg.className = i < lit ? (i === lit - 1 && s.running ? "on peak" : "on") : "";
    });
    const order = ["extract", "transcribe", "write"];
    const cur = running ? order.indexOf(running.stage) : -1;
    $$(".stages [data-stage]").forEach((el) => {
      const i = order.indexOf(el.dataset.stage);
      el.className = i === cur ? "on" : (cur > i ? "done" : "");
    });
  }

  function setSeg(seg, value) {
    $$("button", seg).forEach((b) => b.classList.toggle("on", b.dataset.value === value));
  }

  function applyTextScale(scale) {
    const value = String(scale || 1.2);
    if (document.documentElement.style.getPropertyValue("--text-scale") !== value) {
      document.documentElement.style.setProperty("--text-scale", value);
      window.dispatchEvent(new Event("resize"));  // starfield and tour re-measure
    }
  }

  // ------------------------------------------------------------- panel divider
  // The queue rack gets `split` of the width (0.2–0.8) and the side panel gets the rest.
  // The queue rack keeps at least 28rem (its buttons and row status fit) and the
  // side panel at least 20rem, so neither can be squeezed until things are cut off.
  let splitDragging = false;
  function clampSplit(f) {
    const width = $(".body").getBoundingClientRect().width || 1;
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
    let lo = Math.max(0.2, (28 * rem) / width), hi = Math.min(0.8, 1 - (20 * rem) / width);
    if (lo > hi) lo = hi = Math.min(Math.max(lo / (lo + 1 - hi), 0.2), 0.8);  // too small to choose: share it
    return Math.min(Math.max(Number(f) || 0.5, lo), hi);
  }
  function applySplit(f, announce) {
    f = clampSplit(f);
    const body = $(".body");
    const value = `minmax(0, ${f}fr) auto minmax(0, ${1 - f}fr)`;
    if (body.style.gridTemplateColumns !== value) {
      body.style.gridTemplateColumns = value;
      if (announce) window.dispatchEvent(new Event("resize"));  // starfield and tour re-measure
    }
    const sp = $("#splitter");
    sp.setAttribute("aria-valuenow", String(Math.round(f * 100)));
    sp.setAttribute("aria-valuetext", `Queue ${Math.round(f * 100)}%, side panel ${Math.round((1 - f) * 100)}%`);
    return f;
  }
  function bindSplitter() {
    const sp = $("#splitter");
    sp.setAttribute("aria-valuemin", "20");
    sp.setAttribute("aria-valuemax", "80");
    let current = 0.5;
    const fromX = (x) => { const r = $(".body").getBoundingClientRect(); return (x - r.left) / r.width; };
    const save = (f) => { if (state) state.settings.split = f; saveSetting({ split: f }); };
    sp.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      splitDragging = true;
      sp.setPointerCapture(e.pointerId);
      document.body.classList.add("resizing");
    });
    sp.addEventListener("pointermove", (e) => { if (splitDragging) current = applySplit(fromX(e.clientX), false); });
    const end = () => {
      if (!splitDragging) return;
      splitDragging = false;
      document.body.classList.remove("resizing");
      window.dispatchEvent(new Event("resize"));
      save(current);
    };
    sp.addEventListener("pointerup", end);
    sp.addEventListener("pointercancel", end);
    sp.addEventListener("dblclick", () => { save(applySplit(0.5, true)); toast("Panels split 50 / 50"); });
    sp.addEventListener("keydown", (e) => {
      const now = (state && state.settings.split) || 0.5;
      const step = { ArrowLeft: -0.02, ArrowRight: 0.02 }[e.key];
      if (step) { e.preventDefault(); save(applySplit(now + step, true)); }
      else if (e.key === "Home" || e.key === "Enter") { e.preventDefault(); save(applySplit(0.5, true)); }
    });
    // A smaller window or bigger text can make the saved split too tight: re-check it.
    window.addEventListener("resize", () => { if (!splitDragging && state) applySplit(state.settings.split, false); });
  }

  function renderSettings(s, prev) {
    const st = s.settings;
    applyTextScale(st.text_scale);
    if (!splitDragging) applySplit(st.split, !prev);
    $(".side").classList.toggle("locked", s.running);
    $("#lock-note").hidden = !s.running;
    $$(".seg[data-setting]").forEach((seg) => setSeg(seg, String(st[seg.dataset.setting])));
    $$("input[data-setting]").forEach((cb) => { cb.checked = !!st[cb.dataset.setting]; });
    setKnob(Math.max(0, MODELS.indexOf(st.model)));
    setSeg($("#out-mode"), st.out ? "custom" : (outCustomPending ? "custom" : "next"));
    $("#out-path").hidden = !(st.out || outCustomPending);
    $("#out-path-text").textContent = st.out || "Choose a folder…";
    $$("#formats button[data-fmt]").forEach((b) => b.classList.toggle("on", st.formats.includes(b.dataset.fmt)));
    if (!prev) loadGlossary();
  }

  function renderLog(s) {
    if (!s.log.length) return;
    const con = $("#console");
    const atBottom = con.scrollTop + con.clientHeight >= con.scrollHeight - 30;
    for (const line of s.log) {
      const span = document.createElement("span");
      const t = line.text;
      if (/✓/.test(t)) span.className = "ok";
      else if (/✗|FAILED/.test(t)) span.className = "bad";
      else if (/⚠|■|Skipped/.test(t)) span.className = "warn";
      span.textContent = t + "\n";
      con.appendChild(span);
    }
    while (con.childNodes.length > 1500) con.removeChild(con.firstChild);
    logSeq = s.log_seq;
    if (atBottom) con.scrollTop = con.scrollHeight;
  }

  // ------------------------------------------------------------- knob
  const KNOB_ANGLES = [-120, 0, 120];
  function arcPath(a0, a1) {
    const r = 56, c = 60, rad = (a) => (a - 90) * Math.PI / 180;
    const p = (a) => [c + r * Math.cos(rad(a)), c + r * Math.sin(rad(a))];
    const [x0, y0] = p(a0), [x1, y1] = p(a1);
    const large = Math.abs(a1 - a0) > 180 ? 1 : 0;
    return `M${x0.toFixed(2)} ${y0.toFixed(2)} A${r} ${r} 0 ${large} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
  }
  function setKnob(v) {
    const angle = KNOB_ANGLES[v];
    $("#knob-pointer").style.transform = `rotate(${angle}deg)`;
    $("#knob-arc").setAttribute("d", arcPath(-135, Math.max(angle, -134)));
    $("#knob-model").setAttribute("aria-valuenow", v);
    $("#knob-model").setAttribute("aria-valuetext", MODELS[v]);
    $$(".knob-labels span").forEach((s) => s.classList.toggle("on", Number(s.dataset.v) === v));
    $("#knob-value").textContent = MODEL_NAMES[MODELS[v]];
  }
  function knobValue() { return Math.max(0, MODELS.indexOf(state ? state.settings.model : "large-v3-turbo")); }
  const setModel = guard(async (v) => {
    v = Math.min(2, Math.max(0, v));
    if (v === knobValue()) return;
    setKnob(v);
    state.settings = await api("/api/settings", { model: MODELS[v] });
    toast(v === 2 ? "Best quality (large-v3-turbo)" : v === 1 ? "Balanced (medium) — faster" : "Draft (small) — fastest, rougher");
  });

  // ------------------------------------------------------------- settings events
  let outCustomPending = false;
  // A choice shows at once; the engine confirms it a moment later. Until it has,
  // a status update that left before the click can't switch it back.
  let pendingSettings = {};
  const saveSetting = guard(async (changes) => {
    pendingSettings = { ...pendingSettings, ...changes };
    state.settings = { ...state.settings, ...changes };
    renderSettings(state, state);
    renderBrief(state, state);
    try {
      state.settings = await api("/api/settings", changes);
    } finally {
      for (const k of Object.keys(changes)) if (pendingSettings[k] === changes[k]) delete pendingSettings[k];
    }
    renderSettings(state, state);
    renderBrief(state, state);
  });

  function bindSettings() {
    $$(".seg[data-setting]").forEach((seg) => seg.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      const key = seg.dataset.setting;
      saveSetting({ [key]: key === "text_scale" ? Number(b.dataset.value) : b.dataset.value });
    }));
    $$("input[data-setting]").forEach((cb) => cb.addEventListener("change", () => saveSetting({ [cb.dataset.setting]: cb.checked })));
    $("#formats").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-fmt]");
      if (!b || b.disabled) return;
      const set = new Set(state.settings.formats);
      set.has(b.dataset.fmt) ? set.delete(b.dataset.fmt) : set.add(b.dataset.fmt);
      saveSetting({ formats: [...set] });
    });
    $("#out-mode").addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.value === "next") { outCustomPending = false; saveSetting({ out: "" }); }
      else { outCustomPending = true; renderSettings(state, state); if (!state.settings.out) chooseOutDir(); }
    });
    $("#btn-outdir").addEventListener("click", () => chooseOutDir());
    // GitHub / Buy Me a Coffee / PayPal buttons in Help: opened in the web browser.
    $$("[data-link]").forEach((b) => b.addEventListener("click", guard(async () => {
      await api("/api/link", { name: b.dataset.link });
      toast("Opening in your web browser…");
    })));

    const knob = $("#knob-model");
    let dragY = null, startV = 0;
    knob.addEventListener("pointerdown", (e) => { dragY = e.clientY; startV = knobValue(); knob.setPointerCapture(e.pointerId); });
    knob.addEventListener("pointermove", (e) => {
      if (dragY == null) return;
      const steps = Math.round((dragY - e.clientY) / 28);
      setKnob(Math.min(2, Math.max(0, startV + steps)));
    });
    knob.addEventListener("pointerup", (e) => {
      if (dragY == null) return;
      const moved = Math.abs(dragY - e.clientY) > 4;
      const steps = Math.round((dragY - e.clientY) / 28);
      dragY = null;
      setModel(moved ? startV + steps : (startV + 1) % 3);
    });
    knob.addEventListener("keydown", (e) => {
      if (["ArrowUp", "ArrowRight"].includes(e.key)) { e.preventDefault(); setModel(knobValue() + 1); }
      if (["ArrowDown", "ArrowLeft"].includes(e.key)) { e.preventDefault(); setModel(knobValue() - 1); }
    });
    $$(".knob-labels span").forEach((s) => s.addEventListener("click", () => setModel(Number(s.dataset.v))));
  }

  const chooseOutDir = guard(async () => {
    const r = await api("/api/choose", { kind: "outdir" });
    if (r.settings) state.settings = r.settings;
    if (!r.paths || !r.paths.length) { if (!state.settings.out) outCustomPending = false; }
    else toast("Transcripts will be saved to " + r.paths[0]);
    renderSettings(state, state);
  });

  // ------------------------------------------------------------- queue events
  const addPaths = guard(async (paths) => {
    const r = await api("/api/add", { paths });
    if (r.added) toast(`Added ${r.added} file${r.added === 1 ? "" : "s"}`);
    (r.problems || []).forEach((p) => toast(p, true));
    poll();
  });

  function bindQueue() {
    $("#btn-add-files").addEventListener("click", guard(async () => {
      const r = await api("/api/choose", { kind: "files" });
      if (r.added) toast(`Added ${r.added} file${r.added === 1 ? "" : "s"}`);
      poll();
    }));
    $("#btn-add-folder").addEventListener("click", guard(async () => {
      const r = await api("/api/choose", { kind: "folder" });
      if (r.paths && r.paths.length && !r.added) toast((r.problems && r.problems[0]) || "No new media files in that folder", true);
      else if (r.added) toast(`Added ${r.added} file${r.added === 1 ? "" : "s"}`);
      poll();
    }));
    $("#path-form").addEventListener("submit", (e) => {
      e.preventDefault();
      let p = $("#path-input").value.trim().replace(/^['"]|['"]$/g, "").replace(/\\(.)/g, "$1");
      if (!p) return;
      $("#path-input").value = "";
      addPaths([p]);
    });
    $("#btn-clear").addEventListener("click", guard(async () => { await api("/api/clear", { which: "finished" }); poll(); }));
    $("#rows").addEventListener("click", guard(async (e) => {
      const row = e.target.closest(".row");
      if (!row) return;
      const item = state.items.find((i) => i.id === row.dataset.id);
      const act = e.target.closest("[data-act]");
      if (!act) { selectedId = item.id; renderRows(state); if (item.status === "done") openViewer(item.id, false); return; }
      if (act.dataset.act === "remove") { await api("/api/remove", { id: item.id }); poll(); }
      if (act.dataset.act === "reveal") await api("/api/reveal", { path: item.path });
      if (act.dataset.act === "view") openViewer(item.id, true);
    }));

    $("#btn-start").addEventListener("click", guard(async () => {
      const r = await api("/api/start", {});
      if (!r.ok) toast(r.error, true);
      else toast(`Starting ${r.count} file${r.count === 1 ? "" : "s"} — this Mac stays awake`);
      poll();
    }));
    $("#btn-stop").addEventListener("click", guard(async () => { await api("/api/stop", {}); poll(); }));

    // Drag and drop. In the Mac app the window passes real file paths to the
    // engine directly; a plain browser can't, so it suggests the buttons.
    let depth = 0;
    const isFiles = (e) => e.dataTransfer && [...e.dataTransfer.types].includes("Files");
    window.addEventListener("dragenter", (e) => { if (!isFiles(e)) return; e.preventDefault(); depth++; document.body.classList.add("dragging"); });
    window.addEventListener("dragover", (e) => { if (isFiles(e)) e.preventDefault(); });
    window.addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) document.body.classList.remove("dragging"); });
    window.addEventListener("drop", (e) => {
      e.preventDefault();
      depth = 0;
      document.body.classList.remove("dragging");
      if (!window.pywebview) toast("Drag-and-drop works in the AV Transcriber app. Here, use ＋ FILES / ＋ FOLDER.", true);
      setTimeout(poll, 400);
      setTimeout(poll, 1200);
    });
  }

  function onBatchEnd(s) {
    const r = s.last_run || {};
    const c = r.counts || {};
    if (r.interrupted) toast("Stopped. Press START to continue where it left off.");
    else toast(`Batch finished: ${c.done || 0} done, ${c.skipped || 0} skipped, ${c.failed || 0} failed`, (c.failed || 0) > 0);
    if (viewer.id) loadViewer();
  }

  // ------------------------------------------------------------- tabs
  function showTab(name) {
    $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
    $$(".tabpane").forEach((p) => p.classList.toggle("active", p.id === "tab-" + name));
    if (name === "log") { const c = $("#console"); c.scrollTop = c.scrollHeight; }
  }

  // ------------------------------------------------------------- glossary
  function countTerms(text) {
    const terms = new Set();
    text.split("\n").forEach((raw) => {
      const line = raw.split("#")[0].trim();
      if (!line) return;
      terms.add(line.includes("->") ? line.split("->")[1].trim() : line);
    });
    terms.delete("");
    return terms.size;
  }
  function updateGlossaryCount() {
    const n = countTerms($("#glossary-text").value);
    $("#glossary-count").textContent = `${n} TERM${n === 1 ? "" : "S"}` + (n > 40 ? " · TOO MANY — TRIM IT" : "") + (glossaryDirty ? " · UNSAVED" : "");
    $("#glossary-count").style.color = n > 40 ? "var(--warn)" : "";
  }
  const loadGlossary = guard(async () => {
    const g = await api("/api/glossary");
    if (!glossaryDirty) $("#glossary-text").value = g.text;
    updateGlossaryCount();
  });
  function bindGlossary() {
    $("#glossary-text").addEventListener("input", () => { glossaryDirty = true; updateGlossaryCount(); });
    $("#btn-glossary-save").addEventListener("click", guard(async () => {
      const r = await api("/api/glossary", { text: $("#glossary-text").value });
      glossaryDirty = false;
      updateGlossaryCount();
      toast(`Glossary saved · ${r.terms.length} terms` + (r.truncated ? " (trimmed: keep it short)" : ""));
    }));
  }

  // ------------------------------------------------------------- viewer
  function renderViewerOptions(s) {
    const sel = $("#viewer-select");
    const done = s.items.filter((i) => i.status === "done");
    const key = done.map((i) => i.id).join(",");
    if (sel.dataset.key === key) return;
    sel.dataset.key = key;
    sel.innerHTML = "";
    if (!done.length) {
      const o = document.createElement("option");
      o.textContent = "No finished transcripts yet";
      o.value = "";
      sel.appendChild(o);
      return;
    }
    done.forEach((i) => {
      const o = document.createElement("option");
      o.value = i.id;
      o.textContent = i.name;
      sel.appendChild(o);
    });
    if (viewer.id && done.some((i) => i.id === viewer.id)) sel.value = viewer.id;
  }

  function openViewer(id, switchTab) {
    viewer.id = id;
    $("#viewer-select").value = id;
    if (switchTab) showTab("viewer");
    loadViewer();
  }

  const loadViewer = guard(async () => {
    if (!viewer.id) return;
    viewer.data = await api(`/api/transcript?id=${encodeURIComponent(viewer.id)}`);
    renderViewer();
  });

  function renderViewer() {
    const d = viewer.data;
    const box = $("#viewer-lines");
    box.innerHTML = "";
    if (!d) return;
    const q = $("#viewer-search").value.trim().toLowerCase();
    $("#viewer-meta").textContent = `${(d.language || "?").toUpperCase()} · ${d.model || ""} · ${d.segments.length} LINES`;
    if (!d.segments.length) {
      box.innerHTML = '<div class="empty">No speech detected in this file.</div>';
      return;
    }
    let shown = 0;
    d.segments.forEach((seg) => {
      if (q && !seg.text.toLowerCase().includes(q)) return;
      shown++;
      const line = document.createElement("div");
      line.className = "vline";
      line.title = "Click to copy";
      const t = document.createElement("span");
      t.className = "t";
      t.textContent = stamp(seg.start);
      const txt = document.createElement("span");
      if (q) {
        const i = seg.text.toLowerCase().indexOf(q);
        txt.append(seg.text.slice(0, i));
        const m = document.createElement("mark");
        m.textContent = seg.text.slice(i, i + q.length);
        txt.append(m, seg.text.slice(i + q.length));
      } else txt.textContent = seg.text;
      line.append(t, txt);
      line.addEventListener("click", () => copy(`[${stamp(seg.start)}] ${seg.text}`, "Line copied"));
      box.appendChild(line);
    });
    if (!shown) box.innerHTML = '<div class="empty">No lines match your search.</div>';
    $$(".viewer-actions [data-open]").forEach((b) => { b.disabled = !d.files[b.dataset.open]; });
  }

  async function copy(text, msg) {
    try { await navigator.clipboard.writeText(text); }
    catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text; document.body.appendChild(ta); ta.select();
      document.execCommand("copy"); ta.remove();
    }
    toast(msg);
  }

  function bindViewer() {
    $("#viewer-select").addEventListener("change", (e) => { if (e.target.value) openViewer(e.target.value, false); });
    $("#viewer-search").addEventListener("input", renderViewer);
    $$(".viewer-actions [data-open]").forEach((b) => b.addEventListener("click", guard(async () => {
      if (viewer.data && viewer.data.files[b.dataset.open]) await api("/api/open", { path: viewer.data.files[b.dataset.open] });
    })));
    $("#btn-copy-all").addEventListener("click", () => {
      if (!viewer.data) return;
      copy(viewer.data.segments.map((s) => s.text).join("\n"), "Transcript copied");
    });
    $("#btn-reveal").addEventListener("click", guard(async () => {
      const f = viewer.data && (viewer.data.files.txt || viewer.data.files.json);
      if (f) await api("/api/reveal", { path: f });
    }));
  }

  // ------------------------------------------------------------- brief
  // A tiny Markdown reader for briefs. It builds elements with textContent only,
  // so nothing in a brief can run as code on the page.
  function inline(parent, text) {
    const re = /(\*\*[^*]+\*\*|`[^`]+`|_[^_]+_)/g;
    let last = 0, m;
    while ((m = re.exec(text))) {
      if (m.index > last) parent.append(text.slice(last, m.index));
      const tok = m[0];
      const el = document.createElement(tok[0] === "*" ? "b" : tok[0] === "`" ? "code" : "i");
      el.textContent = tok.slice(tok[0] === "*" ? 2 : 1, tok[0] === "*" ? -2 : -1);
      parent.append(el);
      last = m.index + tok.length;
    }
    if (last < text.length) parent.append(text.slice(last));
  }
  function renderMarkdown(box, md) {
    box.innerHTML = "";
    let list = null, para = null;
    const close = () => { list = null; para = null; };
    for (const raw of md.split("\n")) {
      const line = raw.trimEnd();
      let m;
      if (!line.trim()) { close(); continue; }
      if ((m = line.match(/^(#{1,4})\s+(.*)$/))) {
        close();
        const h = document.createElement("h" + Math.min(m[1].length, 3));
        inline(h, m[2]);
        box.appendChild(h);
      } else if ((m = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/))) {
        para = null;
        if (!list) { list = document.createElement(/^\s*\d/.test(line) ? "ol" : "ul"); box.appendChild(list); }
        const li = document.createElement("li");
        inline(li, m[1]);
        list.appendChild(li);
      } else {
        list = null;
        if (!para) {
          para = document.createElement("p");
          if (/^_.*_$/.test(line.trim())) para.className = "meta";
          box.appendChild(para);
        } else para.append(" ");
        inline(para, line.trim());
      }
    }
  }

  let briefSel = null;          // selected transcript (item id)
  let briefView = null;         // the brief shown: {id, exists, text, path}
  let briefLoaded = null;       // id whose brief was last fetched
  let briefChecked = false;
  let briefTypesKey = "";

  const PT = (t) => (window.AVLocale ? window.AVLocale.t(t) : t);

  function localStatus(b) {
    const l = b.local || {}, pull = b.pull;
    if (pull && pull.state === "running") {
      return ["warn pulse", `Downloading ${pull.model}… ${Math.round((pull.fraction || 0) * 100)}% (about ${pull.size_gb} GB, one time)`, false];
    }
    if (!l.checked) return ["on pulse", "Checking the local AI…", false];
    if (l.error) return ["bad", "Couldn't check the local AI: " + l.error, true];
    if (!l.installed) return ["bad", `Not set up yet: Ollama wasn't found on this computer (${l.memory}). Click SET UP LOCAL AI to see how (free, one time).`, true];
    if (!l.running) return ["warn", "Ollama is installed but didn't start. Click CHECK AGAIN. If that doesn't help, open Ollama yourself, then CHECK AGAIN.", false];
    if (!l.model_ready) return ["warn", `Ready to download ${l.model} (about ${l.model_size_gb} GB, one time) · ${l.memory}`, true];
    return ["on", `Ready · ${l.model_label} · reads about ${Number(l.context).toLocaleString()} tokens at once · ${l.memory}`, false];
  }

  function renderBrief(s, prev) {
    const b = s.brief;
    if (!b) return;
    const st = s.settings;
    const engine = st.brief_engine || "local";
    setSeg($("#brief-engine"), engine);
    $("#brief-local").hidden = engine !== "local";
    $("#brief-claude").hidden = engine !== "claude";

    const [led, text, setup] = localStatus(b);
    $("#brief-local-led").className = "led " + led;
    $("#brief-local-text").textContent = text;
    $("#btn-brief-setup").hidden = !setup;
    $("#btn-brief-setup").textContent = b.local && b.local.running && !b.local.model_ready ? "DOWNLOAD MODEL…" : "SET UP LOCAL AI";

    const c = b.claude || {};
    $("#brief-key-led").className = "led " + (c.has_key ? "on" : "warn");
    $("#brief-key-text").textContent = c.has_key
      ? `API key saved (${c.hint}) · kept in this computer's private app folder, never in the AV Transcriber folder`
      : "No API key saved. Get one at console.anthropic.com › API keys, then paste it here.";
    $("#btn-brief-key-remove").hidden = !c.has_key;

    const types = b.types || [];
    const key = types.map((t) => t.id + ":" + t.label).join("|");
    if (key !== briefTypesKey) {
      briefTypesKey = key;
      const seg = $("#brief-type");
      seg.innerHTML = "";
      types.forEach((t) => {
        const btn = document.createElement("button");
        btn.dataset.value = t.id;
        btn.textContent = t.label.toUpperCase();
        seg.appendChild(btn);
      });
    }
    setSeg($("#brief-type"), st.brief_type);
    if (document.activeElement !== $("#brief-name")) $("#brief-name").value = st.your_name || "";
    $("#brief-after").checked = !!st.brief_after;
    const typeLabel = (types.find((t) => t.id === st.brief_type) || { label: st.brief_type }).label;
    $("#brief-options-sum").textContent = [typeLabel, st.your_name ? "YOU: " + st.your_name : "NAME NOT SET",
      st.brief_followup ? "+ FOLLOW-UP" : "", st.brief_after ? "AUTO" : ""].filter(Boolean).join(" · ").toUpperCase();
    if (!prev || !prev.brief) $("#brief-options").open = !st.your_name;  // open until the name is set

    // The list of finished transcripts.
    const done = s.items.filter((i) => i.status === "done");
    const list = $("#brief-list");
    if (!done.some((i) => i.id === briefSel)) briefSel = done.length ? done[0].id : null;
    const listKey = done.map((i) => `${i.id}:${i.has_brief}:${i.id === briefSel}`).join(",") + "|" + b.queue.join(",") + "|" + (b.job ? b.job.id : "");
    if (list.dataset.key !== listKey) {
      list.dataset.key = listKey;
      list.innerHTML = "";
      if (!done.length) list.innerHTML = '<div class="empty">Finished transcripts appear here.</div>';
      done.forEach((i) => {
        const row = document.createElement("button");
        row.className = "brief-item" + (i.id === briefSel ? " on" : "");
        row.dataset.id = i.id;
        row.setAttribute("role", "option");
        row.setAttribute("aria-selected", String(i.id === briefSel));
        const name = document.createElement("b");
        name.textContent = i.name;
        name.title = i.path;
        const tag = document.createElement("small");
        const working = b.job && b.job.id === i.id, waiting = b.queue.includes(i.id);
        tag.textContent = working ? "WORKING…" : waiting ? "QUEUED" : i.has_brief ? "✓ BRIEF" : (i.duration_text || "");
        if (i.has_brief && !working) tag.className = "has";
        row.append(name, tag);
        list.appendChild(row);
      });
    }
    $("#brief-count").textContent = done.length ? `${done.length} READY · ${done.filter((i) => i.has_brief).length} WITH BRIEF` : "";

    const job = b.job;
    $("#btn-brief-make").disabled = !briefSel;
    $("#btn-brief-stop").hidden = !(job || (b.pull && b.pull.state === "running"));
    const prog = $("#brief-progress");
    if (job && prog.hidden) prog.scrollIntoView({ block: "nearest" });  // show the progress as it starts
    prog.hidden = !job;
    briefJob = job ? { ...job, at: Date.now() } : null;
    if (job) {
      const steps = Math.max(job.steps || 1, 1);
      const frac = job.overall != null ? job.overall
        : Math.min(((Math.max(job.step || 1, 1) - 1) + (job.fraction || 0)) / steps, 1);
      $("#brief-bar").style.width = (frac * 100).toFixed(1) + "%";
      $("#brief-bar").parentElement.classList.toggle("reading", job.state === "running" && job.phase !== "writing");
      $("#brief-pct").textContent = String(Math.round(frac * 100)).padStart(3, "0") + "%";
      const who = job.engine === "claude" ? "CLAUDE · ONLINE" : "LOCAL";
      $("#brief-progress-text").textContent = `${job.name} · ${who} · ${job.label || ""}` + (steps > 1 ? ` · STEP ${job.step}/${steps}` : "");
      tickBriefClock();
      if (job.id === briefSel && job.preview) {
        const out = $("#brief-out");
        out.classList.add("live");
        renderMarkdown(out, job.preview);
        out.scrollTop = out.scrollHeight;
      }
    }
    const pj = prev && prev.brief && prev.brief.job;
    if (pj && (!job || job.id !== pj.id) && b.last && b.last.id === pj.id) {
      $("#brief-out").classList.remove("live");
      if (b.last.ok) toast("Brief ready: " + pj.name);
      else if (!b.last.stopped) toast(b.last.error, true);
      if (b.last.id === briefSel) { briefLoaded = null; loadBrief(true); }
    }
    if (briefSel !== briefLoaded && !(job && job.id === briefSel)) loadBrief(false);
  }

  // Elapsed and TIME LEFT tick every second between status updates.
  let briefJob = null;
  function tickBriefClock() {
    const j = briefJob;
    if (!j) return;
    const since = (Date.now() - j.at) / 1000;
    const elapsed = j.state === "running" && j.elapsed != null ? j.elapsed + since : Math.max(0, Date.now() / 1000 - j.started);
    $("#brief-elapsed").textContent = hms(elapsed);
    const eta = $("#brief-eta");
    const waiting = j.state !== "running";
    eta.textContent = waiting || j.estimating || j.eta == null ? "--:--:--" : hms(Math.max(j.eta - since, 0));
    eta.classList.toggle("calc", !waiting && !!j.estimating);
    eta.parentElement.title = waiting ? "Waits for the transcription to finish"
      : j.estimating ? "Estimating… the first brief on this computer measures its speed"
      : "Estimated time until the brief is ready";
  }
  setInterval(tickBriefClock, 1000);

  const loadBrief = guard(async (force) => {
    const id = briefSel;
    briefLoaded = id;
    const out = $("#brief-out");
    out.classList.remove("live");
    if (!id) { briefView = null; out.innerHTML = '<div class="empty">Pick a transcript, then press MAKE BRIEF.</div>'; updateBriefButtons(); return; }
    const d = await api(`/api/brief?id=${encodeURIComponent(id)}`);
    if (briefSel !== id) return;
    briefView = d;
    if (d.exists) renderMarkdown(out, d.text);
    else {
      const last = state && state.brief && state.brief.last;
      out.innerHTML = "";
      const div = document.createElement("div");
      div.className = "empty" + (last && last.id === id && !last.ok && !last.stopped ? " error" : "");
      div.textContent = last && last.id === id && !last.ok && !last.stopped ? last.error : "No brief yet for this transcript. Press MAKE BRIEF.";
      out.appendChild(div);
    }
    updateBriefButtons();
  });

  function updateBriefButtons() {
    const ok = !!(briefView && briefView.exists);
    $("#btn-brief-open").disabled = !ok;
    $("#btn-brief-copy").disabled = !ok;
    $("#btn-brief-reveal").disabled = !ok;
  }

  // A small yes/no pop-up; resolves true when the user confirms.
  function askConfirm(title, text) {
    const dlg = $("#brief-confirm");
    $("#brief-confirm-title").textContent = PT(title);
    $("#brief-confirm-text").textContent = PT(text);
    dlg.returnValue = "";
    dlg.showModal();
    $("#brief-confirm-send").focus();
    return new Promise((resolve) => dlg.addEventListener("close", () => resolve(dlg.returnValue === "send"), { once: true }));
  }

  function openSetup() {
    const l = (state && state.brief && state.brief.local) || {};
    const body = $("#brief-setup-body");
    body.innerHTML = "";
    const p = (text) => { const el = document.createElement("p"); el.textContent = PT(text); body.appendChild(el); return el; };
    const win = window.AVLocale && window.AVLocale.isWin;
    const canPull = l.running && !l.model_ready;
    if (canPull) {
      p(`This computer: ${l.memory}. The best fit is ${l.model} (${l.model_label}).`);
      p(`It is a one-time download of about ${l.model_size_gb} GB. It needs internet once; after that, LOCAL briefs work fully offline. The NETWORK light shows ONLINE while it downloads.`);
    } else {
      p("LOCAL briefs use Ollama, a free app that runs AI models on this computer. Setting it up is a one-time step:");
      const ol = document.createElement("ol");
      ol.className = "tips";
      const steps = win
        ? ["Open the AV Transcriber folder in File Explorer.", "Double-click setup_local_ai.bat.", "Follow the messages. It installs Ollama with winget, then asks before downloading the model."]
        : ["Open Terminal and go to the AV Transcriber folder (cd ~/Documents/AVTool).", "Type: bash setup_local_ai.command and press Return.", "Follow the messages. It installs Ollama with Homebrew, then asks before downloading the model."];
      steps.forEach((t) => { const li = document.createElement("li"); li.textContent = t; ol.appendChild(li); });
      body.appendChild(ol);
      if (l.model) p(`For this computer (${l.memory}) it picks ${l.model}: about ${l.model_size_gb} GB, downloaded once. Your normal transcription setup never downloads it.`);
      p("Then come back here and click CHECK AGAIN.");
      p(win ? "Already ran it? The setup writes a log: %LOCALAPPDATA%\\AV Transcriber\\setup_local_ai.log. Its last lines say what went wrong."
            : "Already ran it? The setup writes a log: ~/Library/Logs/AV Transcriber setup_local_ai.log. Its last lines say what went wrong.");
    }
    $("#brief-setup-pull").hidden = !canPull;
    const dlg = $("#brief-setup");
    dlg.returnValue = "";
    dlg.showModal();
    dlg.addEventListener("close", guard(async () => {
      if (dlg.returnValue === "pull") {
        const r = await api("/api/brief/pull", {});
        if (!r.ok) toast(r.error, true); else toast(`Downloading ${r.model} (about ${r.size_gb} GB)…`);
        poll();
      }
    }), { once: true });
  }

  function bindBrief() {
    $("#brief-engine").addEventListener("click", guard(async (e) => {
      const btn = e.target.closest("button");
      if (!btn || btn.dataset.value === state.settings.brief_engine) return;
      const changes = { brief_engine: btn.dataset.value };
      if (btn.dataset.value === "claude" && state.settings.brief_after) {
        const yes = await askConfirm("Send new transcripts to Claude automatically?",
          "\"Make a brief after transcribing\" is on. With CLAUDE, the text of each new transcript will be sent to Anthropic when it finishes.");
        if (!yes) changes.brief_after = false;
      }
      saveSetting(changes);
    }));
    $("#brief-type").addEventListener("click", (e) => {
      const btn = e.target.closest("button");
      if (btn) saveSetting({ brief_type: btn.dataset.value });
    });
    $("#brief-name").addEventListener("change", (e) => saveSetting({ your_name: e.target.value.trim() }));
    $("#brief-name").addEventListener("keydown", (e) => { if (e.key === "Enter") e.target.blur(); });
    $("#brief-after").addEventListener("change", guard(async (e) => {
      let on = e.target.checked;
      if (on && state.settings.brief_engine === "claude") {
        on = await askConfirm("Send new transcripts to Claude automatically?",
          "With CLAUDE, the text of each new transcript will be sent to Anthropic as soon as it finishes, without asking each time.");
      }
      e.target.checked = on;
      saveSetting({ brief_after: on });
    }));
    $("#brief-list").addEventListener("click", (e) => {
      const row = e.target.closest(".brief-item");
      if (!row) return;
      briefSel = row.dataset.id;
      $("#brief-list").dataset.key = "";
      renderBrief(state, state);
    });
    $("#btn-brief-make").addEventListener("click", guard(async () => {
      const item = state.items.find((i) => i.id === briefSel);
      if (!item) return;
      const engine = state.settings.brief_engine || "local";
      const body = { id: item.id, engine };
      if (engine === "claude") {
        if (!state.brief.claude.has_key) { toast("Paste your Claude API key first (CLAUDE › API key).", true); $("#brief-key").focus(); return; }
        const yes = await askConfirm("Send this transcript to Claude?",
          `“${item.name}” (${item.duration_text || "unknown length"}): its transcript text will be sent to Anthropic to write the brief.`);
        if (!yes) return;
        body.confirm_online = true;
      }
      const r = await api("/api/brief/start", body);
      if (!r.ok) toast(r.error, true);
      else toast(engine === "claude" ? "Sending the transcript text to Claude…" : (state.running ? "Brief queued: it starts when transcription finishes" : "Writing the brief on this computer…"));
      poll();
    }));
    $("#btn-brief-stop").addEventListener("click", guard(async () => { await api("/api/brief/stop", {}); poll(); }));
    $("#btn-brief-check").addEventListener("click", guard(async () => {
      await api("/api/brief/check", {});
      toast("Looking for the local AI…");
      setTimeout(poll, 800);
    }));
    $("#btn-brief-setup").addEventListener("click", openSetup);
    $("#brief-key-form").addEventListener("submit", guard(async (e) => {
      e.preventDefault();
      const input = $("#brief-key");
      const key = input.value.trim();
      if (!key) return;
      input.value = "";  // the key never stays on the page
      await api("/api/brief/key", { key });
      toast("API key saved on this computer");
      poll();
    }));
    $("#btn-brief-key-remove").addEventListener("click", guard(async () => {
      await api("/api/brief/key", { key: "" });
      toast("API key removed from this computer");
      poll();
    }));
    $("#btn-brief-open").addEventListener("click", guard(async () => { if (briefView && briefView.exists) await api("/api/open", { path: briefView.path }); }));
    $("#btn-brief-reveal").addEventListener("click", guard(async () => { if (briefView && briefView.exists) await api("/api/reveal", { path: briefView.path }); }));
    $("#btn-brief-copy").addEventListener("click", () => { if (briefView && briefView.exists) copy(briefView.text, "Brief copied"); });
  }

  // ------------------------------------------------------------- boot
  // Shared with help.js (tour, Help Center, shortcuts).
  window.AVTool = { api, toast, getState: () => state, showTab, saveSetting };

  function boot() {
    $$(".tab").forEach((t) => t.addEventListener("click", () => {
      showTab(t.dataset.tab);
      if (t.dataset.tab === "glossary") loadGlossary();
      if (t.dataset.tab === "brief") {
        if (!briefChecked) { briefChecked = true; api("/api/brief/check", {}).then(() => setTimeout(poll, 900)).catch(() => {}); }
        briefLoaded = null;
      }
      if (t.dataset.tab === "viewer" && !viewer.id) {
        const v = $("#viewer-select").value;
        if (v) openViewer(v, false);
      }
    }));
    bindSettings();
    bindQueue();
    bindGlossary();
    bindViewer();
    bindBrief();
    bindSplitter();
    setKnob(2);
    if (!TOKEN) $("#now-text").textContent = "OPEN THIS PAGE FROM THE AVTOOL APP";
    poll();
  }
  boot();
})();
