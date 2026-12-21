/* TalentLens front end: no framework, no build step. */
(() => {
  "use strict";

  const MAX_FILES = 30;
  const MAX_MB = 5;
  const MIN_JD = 80;
  const ALLOWED = [".pdf", ".docx", ".txt"];
  const DEFAULT_WEIGHTS = { required: 0.35, relevance: 0.20, semantic: 0.15, experience: 0.10, ats: 0.10, nice: 0.10 };
  const LABELS = {
    required: "Must-have skills", relevance: "Relevant work & projects", semantic: "Text similarity",
    experience: "Experience", ats: "ATS score", nice: "Nice-to-haves",
  };
  const COLOR = { required: "#257de0", relevance: "#f47230", semantic: "#00b894", experience: "#f2a600", ats: "#ee7fac", nice: "#008a17" };

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const state = {
    samples: [],
    required: [],
    nice: [],
    files: [],          // {file, error}
    screening: null,
    weights: { ...DEFAULT_WEIGHTS },
    filter: "all",
    query: "",
    view: "list",
    open: new Set(),
  };

  // ------------------------------------------------------------- network ---
  async function api(path, opts = {}) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), opts.timeout || 90000);
    let res;
    try {
      res = await fetch(path, { ...opts, signal: ctrl.signal });
    } catch (err) {
      throw new Error(err.name === "AbortError"
        ? "The server took too long to answer. Try fewer files at once."
        : "Can't reach the server. Check your connection and try again.");
    } finally {
      clearTimeout(timer);
    }
    const body = res.headers.get("content-type")?.includes("json") ? await res.json() : null;
    if (!res.ok) {
      const d = body?.detail;
      const err = new Error(typeof d === "string" ? d : d?.message || `Request failed (${res.status}).`);
      err.fileErrors = d?.errors || [];
      throw err;
    }
    return body;
  }

  let toastTimer;
  function toast(msg, isError = false) {
    const el = $("#toast");
    el.textContent = msg;
    el.classList.toggle("is-error", isError);
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (el.hidden = true), isError ? 7000 : 3500);
  }

  function busy(btn, on, label) {
    if (on) { btn.dataset.busy = "1"; btn.dataset.label = btn.textContent; btn.textContent = label; btn.disabled = true; }
    else { delete btn.dataset.busy; btn.textContent = btn.dataset.label || btn.textContent; btn.disabled = false; }
  }

  // -------------------------------------------------------- job & chips ---
  const jd = $("#description");
  const updateCount = () => {
    const n = jd.value.trim().length;
    $("#jd-count").textContent = n < MIN_JD ? `${n} characters (at least ${MIN_JD} needed)` : `${n.toLocaleString()} characters`;
  };
  jd.addEventListener("input", updateCount);

  async function analyze() {
    const description = jd.value.trim();
    if (description.length < MIN_JD) {
      toast(`Paste a fuller job description: at least ${MIN_JD} characters.`, true);
      jd.focus();
      return false;
    }
    const btn = $("#analyze-btn");
    busy(btn, true, "Reading…");
    try {
      const r = await api("/api/jobs/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: $("#title").value, description }),
      });
      state.required = r.required_skills;
      state.nice = r.nice_skills;
      $("#min-years").value = r.min_years ?? "";
      $("#jd-warnings").innerHTML = r.warnings.map((w) => `<p class="note">${esc(w)}</p>`).join("");
      renderChips();
      $("#req-step").hidden = false;
      $("#upload-step").hidden = false;
      return true;
    } catch (e) {
      toast(e.message, true);
      return false;
    } finally {
      busy(btn, false);
    }
  }
  $("#analyze-btn").addEventListener("click", analyze);

  function renderChips() {
    const chip = (skill, list) => `
      <li class="chip">
        <button type="button" class="chip-move" data-skill="${esc(skill)}" data-from="${list}"
          title="Move to ${list === "required" ? "nice to have" : "must have"}">${esc(skill)}</button>
        <button type="button" class="chip-remove" data-skill="${esc(skill)}" data-from="${list}" aria-label="Remove ${esc(skill)}">×</button>
      </li>`;
    $("#req-list").innerHTML = state.required.map((s) => chip(s, "required")).join("");
    $("#nice-list").innerHTML = state.nice.map((s) => chip(s, "nice")).join("");
    updateSteps();
  }

  $(".job").addEventListener("click", (e) => {
    const btn = e.target.closest(".chip-move, .chip-remove");
    if (!btn) return;
    const { skill, from } = btn.dataset;
    state[from] = state[from].filter((s) => s !== skill);
    if (btn.classList.contains("chip-move")) {
      const to = from === "required" ? "nice" : "required";
      if (!state[to].includes(skill)) state[to].push(skill);
    }
    renderChips();
  });

  $$(".chip-input").forEach((input) =>
    input.addEventListener("keydown", (e) => {
      if (e.key !== "Enter") return;
      e.preventDefault();
      const target = input.dataset.target;
      const other = target === "required" ? "nice" : "required";
      input.value.split(",").map((s) => s.trim()).filter(Boolean).forEach((s) => {
        s = s.slice(0, 60);
        if (state[target].length >= 40) return toast("Keep each list to 40 skills or fewer.", true);
        state[other] = state[other].filter((x) => x.toLowerCase() !== s.toLowerCase());
        if (!state[target].some((x) => x.toLowerCase() === s.toLowerCase())) state[target].push(s);
      });
      input.value = "";
      renderChips();
    })
  );

  // ------------------------------------------------------------- files ---
  const fileInput = $("#files");
  const dz = $("#dropzone");

  function addFiles(list) {
    for (const file of list) {
      if (state.files.some((f) => f.file.name === file.name && f.file.size === file.size)) continue;
      const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
      let error = null;
      if (!ALLOWED.includes(ext)) error = "Not a PDF, DOCX or TXT file";
      else if (file.size === 0) error = "Empty file";
      else if (file.size > MAX_MB * 1024 * 1024) error = `Larger than ${MAX_MB} MB`;
      state.files.push({ file, error });
    }
    renderFiles();
  }

  function renderFiles() {
    const good = state.files.filter((f) => !f.error).length;
    $("#file-list").innerHTML = state.files.map((f, i) => `
      <li class="${f.error ? "is-bad" : ""}">
        <span class="name">${esc(f.file.name)}</span>
        <span>${f.error ? esc(f.error) : `${Math.max(1, Math.round(f.file.size / 1024))} KB`}</span>
        <button type="button" data-remove="${i}" aria-label="Remove ${esc(f.file.name)}">×</button>
      </li>`).join("");
    if (good > MAX_FILES) toast(`You added ${good} files. Screen up to ${MAX_FILES} at a time.`, true);
    const btn = $("#rank-btn");
    if (!btn.dataset.busy) {
      btn.disabled = good === 0;
      btn.textContent = good === 0 ? "Add resumes to rank" : `Rank ${good} candidate${good > 1 ? "s" : ""}`;
    }
    updateSteps();
  }

  function updateSteps() {
    const steps = $$(".step");
    steps[0]?.classList.toggle("is-done", !$("#req-step").hidden);
    steps[1]?.classList.toggle("is-done", !$("#req-step").hidden && (state.required.length + state.nice.length) > 0);
    steps[2]?.classList.toggle("is-done", state.files.some((f) => !f.error));
  }

  $("#file-list").addEventListener("click", (e) => {
    const i = e.target.closest("[data-remove]")?.dataset.remove;
    if (i === undefined) return;
    state.files.splice(Number(i), 1);
    renderFiles();
  });
  fileInput.addEventListener("change", () => { addFiles(fileInput.files); fileInput.value = ""; });
  dz.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileInput.click(); } });
  ["dragenter", "dragover"].forEach((t) => dz.addEventListener(t, (e) => { e.preventDefault(); dz.classList.add("is-over"); }));
  ["dragleave", "drop"].forEach((t) => dz.addEventListener(t, (e) => { e.preventDefault(); dz.classList.remove("is-over"); }));
  dz.addEventListener("drop", (e) => addFiles(e.dataTransfer.files));

  // -------------------------------------------------------------- rank ---
  function showView(view) {
    $("#empty").hidden = view !== "empty";
    $("#loading").hidden = view !== "loading";
    $("#results").hidden = view !== "results";
    $(".ledger").setAttribute("aria-busy", String(view === "loading"));
  }

  async function rank() {
    const description = jd.value.trim();
    if (description.length < MIN_JD) return toast(`Paste a fuller job description: at least ${MIN_JD} characters.`, true);
    const good = state.files.filter((f) => !f.error);
    if (!good.length) return toast("Add at least one resume to screen.", true);
    if (good.length > MAX_FILES) return toast(`Screen up to ${MAX_FILES} resumes at a time.`, true);
    if (!state.required.length && !state.nice.length) toast("No skills listed, so ranking uses text similarity and experience only.");

    const fd = new FormData();
    fd.append("title", $("#title").value.trim() || "Untitled role");
    fd.append("description", description);
    fd.append("required_skills", JSON.stringify(state.required));
    fd.append("nice_skills", JSON.stringify(state.nice));
    fd.append("min_years", $("#min-years").value);
    fd.append("blind", $("#blind").checked);
    fd.append("weights", JSON.stringify(state.weights));
    good.forEach((f) => fd.append("files", f.file));

    const btn = $("#rank-btn");
    busy(btn, true, "Ranking…");
    showView("loading");
    const msgs = [`Reading ${good.length} resume${good.length > 1 ? "s" : ""}…`, "Finding skills and experience…", "Comparing with the job description…", "Writing explanations…"];
    let mi = 0;
    $("#loading-msg").textContent = msgs[0];
    const ticker = setInterval(() => { mi = Math.min(mi + 1, msgs.length - 1); $("#loading-msg").textContent = msgs[mi]; }, 700);
    try {
      const s = await api("/api/screenings", { method: "POST", body: fd });
      state.open.clear();
      state.filter = "all";
      state.query = ""; $("#search").value = "";
      showScreening(s);
      loadHistory();
      if (window.matchMedia("(max-width: 900px)").matches) $(".ledger").scrollIntoView({ behavior: "smooth" });
    } catch (e) {
      showView(state.screening ? "results" : "empty");
      const extra = e.fileErrors?.length ? " " + e.fileErrors.map((f) => `${f.filename}: ${f.error}`).join(" ") : "";
      toast(e.message + extra, true);
    } finally {
      clearInterval(ticker);
      busy(btn, false);
      renderFiles();
    }
  }
  $("#rank-btn").addEventListener("click", rank);

  // ------------------------------------------------------------ results ---
  function scoreWith(c, w) {
    let num = 0, den = 0;
    for (const k of Object.keys(w)) {
      const v = c.components[k];
      if (v === null || v === undefined) continue;
      num += w[k] * v; den += w[k];
    }
    return den ? Math.round((1000 * num) / den) / 10 : 0;
  }
  const tier = (s) => (s >= 75 ? ["Strong match", "strong"] : s >= 55 ? ["Potential match", "potential"] : ["Weak match", "weak"]);

  function showScreening(s) {
    state.screening = s;
    $("#toast").hidden = true;
    state.weights = { ...DEFAULT_WEIGHTS, ...(s.config?.weights || {}) };
    history.replaceState(null, "", `?s=${s.id}`);
    syncWeightInputs();
    $("#ledger-heading").textContent = s.title;
    const when = new Date(s.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
    $("#ledger-sub").textContent = `Screened ${when}${s.config?.blind ? ", blind mode" : ""}`;
    $("#export").href = `/api/screenings/${s.id}/export.csv`;
    $("#file-errors").innerHTML = s.errors.length
      ? `<strong>${s.errors.length} file${s.errors.length > 1 ? "s" : ""} not scored</strong><ul>${s.errors.map((e) => `<li><b>${esc(e.filename)}</b>: ${esc(e.error)}</li>`).join("")}</ul>`
      : "";
    renderResults(false);
    showView("results");
  }

  function renderStats(cands) {
    const strong = cands.filter((c) => c.liveScore >= 75).length;
    const short = cands.filter((c) => c.status === "shortlisted").length;
    const top = cands.length ? Math.max(...cands.map((c) => c.liveScore)) : 0;
    $("#stats").innerHTML = [
      ["Resumes scored", cands.length],
      ["Strong matches", strong],
      ["Top score", top.toFixed(0)],
      ["Shortlisted", short],
    ].map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
    const counts = { all: cands.length, shortlisted: short, pending: cands.filter((c) => c.status === "pending").length, rejected: cands.filter((c) => c.status === "rejected").length };
    $$(".filter").forEach((b) => {
      b.innerHTML = `${b.textContent.replace(/\s*\d+$/, "")}<span class="count">${counts[b.dataset.filter]}</span>`;
      b.classList.toggle("is-active", b.dataset.filter === state.filter);
      b.setAttribute("aria-selected", String(b.dataset.filter === state.filter));
    });
  }

  function rowHTML(c, position) {
    const [tierLabel, tierKey] = tier(c.liveScore);
    const meta = [c.profile?.seniority && c.profile.seniority !== "Not stated" ? c.profile.seniority : null,
      c.years != null ? `${c.years} yrs experience` : "Experience not found", c.education, c.email]
      .filter(Boolean).map(esc).join(", ");
    const atsScore = c.ats ? Math.round(c.ats.score) : null;
    const chips = `${atsScore != null ? `<span class="chip-stat" title="ATS resume score: ${esc(c.ats.grade)}">ATS <b>${atsScore}</b></span>` : ""}
      ${c.percentile != null && state.screening.candidates.length > 1 ? `<span class="chip-stat" title="Share of this pool ranked below">Beats <b>${c.percentile}%</b></span>` : ""}`;
    const marks = [
      ...c.matched_required.map((s) => (c.listed_only || []).includes(s)
        ? `<span class="hl hl-listed" title="Listed, but not shown in any role or project">${esc(s)}</span>`
        : `<span class="hl" title="Required skill used in a role or project">${esc(s)}</span>`),
      ...c.matched_nice.map((s) => `<span class="hl hl-nice" title="Nice-to-have found">${esc(s)}</span>`),
      ...c.missing_required.map((s) => `<span class="miss" title="Required skill not found">${esc(s)}</span>`),
    ].join("");
    const isOpen = state.open.has(c.id);
    // How many of the score's points each factor contributed.
    let den = 0;
    for (const k of Object.keys(LABELS)) if (c.components[k] != null) den += state.weights[k];
    const segs = Object.keys(LABELS).filter((k) => c.components[k] != null).map((k) => {
      const pts = den ? (100 * state.weights[k] * c.components[k]) / den : 0;
      return `<i class="seg" style="width:${pts}%;background:${COLOR[k]}" title="${LABELS[k]}: ${pts.toFixed(1)} points"></i>`;
    }).join("");
    const bars = Object.keys(LABELS).map((k) => {
      const v = c.components[k];
      if (v === null || v === undefined) return `<div class="bar na"><span>${LABELS[k]}</span><span>Not used</span></div>`;
      return `<div class="bar"><span>${LABELS[k]} <span class="muted">(weight ${Math.round(state.weights[k] * 100)})</span></span><span>${Math.round(v * 100)}%</span>
        <div class="track"><div class="fill" style="width:${Math.round(v * 100)}%"></div></div></div>`;
    }).join("");
    const evidence = Object.entries(c.evidence || {}).filter(([, v]) => v).slice(0, 4)
      .map(([k, v]) => `<blockquote><b>${esc(k)}</b>: ${esc(v)}</blockquote>`).join("");
    return `
      <li class="row ${c.status === "rejected" ? "is-rejected" : ""}" data-id="${c.id}">
        <div class="row-main">
          <div class="rank">${position}</div>
          <div class="score tier-${tierKey}"><span class="score-num">${c.liveScore.toFixed(0)}</span><small>${tierLabel}</small>
            <span class="contrib" role="img" aria-label="Score made up of: ${Object.keys(LABELS).filter((k) => c.components[k] != null).map((k) => LABELS[k]).join(", ")}">${segs}</span></div>
          <div class="who">
            <h3>${esc(c.display_name)} <span class="chips-inline">${chips}</span></h3>
            <p class="meta">${meta}</p>
            <p class="summary">${esc(c.summary)}</p>
            <div class="marks">${marks}</div>
            ${c.flags.length ? `<div class="flags">${c.flags.map((f) => `<span class="flag">${esc(f)}</span>`).join("")}</div>` : ""}
            <div class="row-links">
              <button type="button" class="btn btn-secondary btn-small open-profile">Full profile and ATS report</button>
              <button type="button" class="toggle-detail" aria-expanded="${isOpen}">${isOpen ? "Hide score breakdown" : "Show score breakdown"}</button>
            </div>
          </div>
          <div class="row-actions">
            <button type="button" class="btn btn-secondary btn-short" data-status="shortlisted" aria-pressed="${c.status === "shortlisted"}">${c.status === "shortlisted" ? "Shortlisted" : "Shortlist"}</button>
            <button type="button" class="btn btn-ghost btn-reject" data-status="rejected" aria-pressed="${c.status === "rejected"}">${c.status === "rejected" ? "Rejected" : "Reject"}</button>
          </div>
          ${isOpen ? `<div class="detail">
            <div class="bars">${bars}</div>
            <div class="evidence">
              <h4>Where the skills appear</h4>
              ${evidence || `<p class="muted">No required skills matched.</p>`}
              ${c.other_skills?.length ? `<p class="other">Also mentions: ${c.other_skills.map(esc).join(", ")}</p>` : ""}
              <p class="other">File: ${esc(c.filename)}</p>
            </div>
          </div>` : ""}
        </div>
      </li>`;
  }

  function renderResults(animate) {
    const list = $("#candidates");
    const before = new Map($$(".row", list).map((el) => [el.dataset.id, el.getBoundingClientRect().top]));
    const cands = state.screening.candidates;
    cands.forEach((c) => (c.liveScore = scoreWith(c, state.weights)));
    const sorted = [...cands].sort((a, b) => b.liveScore - a.liveScore);
    renderStats(sorted);
    const q = state.query.trim().toLowerCase();
    const matchesQuery = (c) => !q || [c.display_name, c.filename, ...c.matched_required, ...c.matched_nice, ...(c.other_skills || [])]
      .some((v) => String(v || "").toLowerCase().includes(q));
    const visible = sorted.filter((c) => (state.filter === "all" || c.status === state.filter) && matchesQuery(c));
    list.innerHTML = visible.length
      ? visible.map((c) => rowHTML(c, sorted.indexOf(c) + 1)).join("")
      : q ? `<li class="empty-filter">No candidates match “${esc(state.query)}”.</li>`
      : `<li class="empty-filter">${state.filter === "shortlisted" ? "Nobody shortlisted yet. Use Shortlist on a candidate to add them here." : state.filter === "rejected" ? "No rejected candidates." : "Everyone has been reviewed."}</li>`;

    // FLIP: rows glide to their new rank when weights change.
    if (animate && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      $$(".row", list).forEach((el) => {
        const prev = before.get(el.dataset.id);
        if (prev === undefined) return;
        const dy = prev - el.getBoundingClientRect().top;
        if (!dy) return;
        el.animate([{ transform: `translateY(${dy}px)` }, { transform: "translateY(0)" }], { duration: 320, easing: "cubic-bezier(.2,.7,.2,1)" });
      });
    }
    state.sorted = sorted;
    if (window.TLInsights) {
      if (state.view === "analytics") TLInsights.renderAnalytics(state.screening, state.weights, sorted, openProfile);
      TLInsights.refreshProfile(profileContext());
    }
  }

  function profileContext() {
    return { screening: state.screening, weights: state.weights, sorted: state.sorted || [], onStatus: setStatusFromPanel };
  }
  function openProfile(id) {
    if (!window.TLInsights) return toast("The profile view hasn't loaded. Refresh the page.", true);
    TLInsights.openProfile(id, profileContext());
  }
  async function setStatusFromPanel(id, status) {
    const c = state.screening.candidates.find((x) => x.id === id);
    if (c) await setStatus(c, c.status === status ? "pending" : status);
  }

  async function setStatus(c, next) {
    const prev = c.status;
    c.status = next;
    renderResults(false);
    try {
      await api(`/api/screenings/${state.screening.id}/candidates/${c.id}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: next }),
      });
      toast(next === "shortlisted" ? `${c.display_name} shortlisted` : next === "rejected" ? `${c.display_name} rejected` : `${c.display_name} moved back to not reviewed`);
    } catch (err) {
      c.status = prev;
      renderResults(false);
      toast(`Couldn't save that change. ${err.message}`, true);
    }
  }

  function setView(view) {
    state.view = view;
    $$(".view-tab").forEach((t) => { const on = t.dataset.view === view; t.classList.toggle("is-active", on); t.setAttribute("aria-selected", String(on)); });
    $("#analytics").hidden = view !== "analytics";
    $("#list-view").hidden = view !== "list";
    if (state.screening) renderResults(false);
  }
  $$(".view-tab").forEach((t) => t.addEventListener("click", () => setView(t.dataset.view)));

  $("#candidates").addEventListener("click", async (e) => {
    const row = e.target.closest(".row");
    if (!row) return;
    const c = state.screening.candidates.find((x) => x.id === row.dataset.id);
    if (e.target.closest(".open-profile")) return openProfile(c.id);
    if (e.target.closest(".toggle-detail")) {
      state.open.has(c.id) ? state.open.delete(c.id) : state.open.add(c.id);
      return renderResults(false);
    }
    const btn = e.target.closest("[data-status]");
    if (!btn) return;
    setStatus(c, c.status === btn.dataset.status ? "pending" : btn.dataset.status);
  });

  $$(".filter").forEach((b) => b.addEventListener("click", () => { state.filter = b.dataset.filter; renderResults(false); }));
  $("#search").addEventListener("input", (e) => { state.query = e.target.value; if (state.screening) renderResults(false); });

  // ------------------------------------------------------------ weights ---
  function syncWeightInputs() {
    $$("[data-w]").forEach((input) => {
      input.value = Math.round(state.weights[input.dataset.w] * 100);
      input.nextElementSibling.textContent = input.value;
    });
  }
  $$("[data-w]").forEach((input) => input.addEventListener("input", () => {
    input.nextElementSibling.textContent = input.value;
    const raw = Object.fromEntries($$("[data-w]").map((i) => [i.dataset.w, Number(i.value)]));
    const total = Object.values(raw).reduce((a, b) => a + b, 0);
    if (!total) return toast("At least one factor needs some weight.", true);
    state.weights = Object.fromEntries(Object.entries(raw).map(([k, v]) => [k, v / total]));
    renderResults(true);
  }));
  $("#reset-weights").addEventListener("click", () => { state.weights = { ...DEFAULT_WEIGHTS }; syncWeightInputs(); renderResults(true); });

  // ------------------------------------------------- export, delete, history ---
  $("#delete").addEventListener("click", async () => {
    const s = state.screening;
    if (!s || !confirm(`Delete the screening “${s.title}”? This can't be undone.`)) return;
    try {
      await api(`/api/screenings/${s.id}`, { method: "DELETE" });
      state.screening = null;
      history.replaceState(null, "", "/");
      showView("empty");
      loadHistory();
      toast("Screening deleted");
    } catch (e) { toast(e.message, true); }
  });

  async function loadHistory() {
    try {
      const items = await api("/api/screenings");
      $("#history").innerHTML = `<option value="">${items.length ? "Past screenings" : "No past screenings"}</option>` +
        items.map((i) => `<option value="${i.id}">${esc(i.title)} (${i.candidates})</option>`).join("");
    } catch { /* history is optional; the main flow still works */ }
  }

  async function openScreening(id) {
    showView("loading");
    try {
      const s = await api(`/api/screenings/${encodeURIComponent(id)}`);
      $("#title").value = s.title;
      jd.value = s.description;
      updateCount();
      state.required = s.config.required_skills || [];
      state.nice = s.config.nice_skills || [];
      $("#min-years").value = s.config.min_years ?? "";
      $("#blind").checked = !!s.config.blind;
      $("#jd-warnings").innerHTML = "";
      renderChips();
      $("#req-step").hidden = $("#upload-step").hidden = false;
      state.open.clear(); state.filter = "all"; state.query = ""; $("#search").value = "";
      showScreening(s);
    } catch (e) {
      history.replaceState(null, "", "/");
      showView("empty");
      toast(e.message, true);
    }
  }
  $("#history").addEventListener("change", (e) => { if (e.target.value) openScreening(e.target.value); e.target.value = ""; });

  // ------------------------------------------------------------ samples ---
  async function loadSample(id) {
    const job = state.samples.find((j) => j.id === id);
    if (!job) return false;
    $("#title").value = job.title;
    jd.value = job.description;
    updateCount();
    return analyze();
  }
  $("#sample-job").addEventListener("change", (e) => { if (e.target.value) loadSample(e.target.value); });

  $("#quick-demo").addEventListener("click", async () => {
    if (!state.samples.length) return toast("Sample jobs haven't loaded. Refresh the page and try again.", true);
    $("#sample-job").value = state.samples[0].id;
    if (await loadSample(state.samples[0].id)) {
      $("#upload-step").scrollIntoView({ behavior: "smooth", block: "center" });
      $("#dropzone").focus({ preventScroll: true });
      toast("Sample job loaded. Now add the resumes you want to screen.");
    }
  });

  // --------------------------------------------------------------- boot ---
  (async function init() {
    updateCount();
    syncWeightInputs();
    renderFiles();
    try {
      state.samples = await api("/api/samples/jobs");
      // Backend role first: it shows either-or requirements and the scanned-PDF guardrail.
      state.samples.sort((a, b) => (a.id.startsWith("backend") ? -1 : b.id.startsWith("backend") ? 1 : 0));
      $("#sample-job").innerHTML = `<option value="">Load a sample…</option>` +
        state.samples.map((j) => `<option value="${j.id}">${esc(j.title)}</option>`).join("");
    } catch (e) {
      toast(e.message, true);
    }
    loadHistory();
    const sid = new URLSearchParams(location.search).get("s");
    if (sid) openScreening(sid);
  })();
})();
