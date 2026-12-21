/* TalentLens: candidate profile panel and pool analytics.
   Charts: Chart.js (radar, stacked bars, scatter, bars) + plain HTML for the
   skill heatmap, career timeline and ATS checklist. Every chart has a text or
   table equivalent, so nothing depends on colour alone or on the CDN loading. */
(() => {
  "use strict";

  const FACTORS = ["required", "relevance", "semantic", "experience", "ats", "nice"];
  const LABELS = {
    required: "Must-have skills", relevance: "Relevant work & projects", semantic: "Text similarity",
    experience: "Experience", ats: "ATS score", nice: "Nice-to-haves",
  };
  // Validated categorical palette (fixed order, never cycled).
  const COLOR = { required: "#257de0", relevance: "#f47230", semantic: "#00b894", experience: "#f2a600", ats: "#ee7fac", nice: "#008a17" };
  const INK = "#18222F", MUTED = "#5E6873", RULE = "#C9D5E3", SURFACE = "#FBFCFA";
  const STATUS = { applied: "Used in work", listed: "Listed only", missing: "Missing" };

  const $ = (s, r = document) => r.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pct = (v) => (v == null ? "n/a" : `${Math.round(v * 100)}%`);
  const charts = {};
  const hasChart = () => typeof window.Chart === "function";

  function chart(id, config) {
    charts[id]?.destroy();
    const el = document.getElementById(id);
    if (!el) return;
    if (!hasChart()) {
      el.replaceWith(Object.assign(document.createElement("p"), { className: "chart-fallback", id, textContent: "Chart couldn't load (are you offline?). The same numbers are listed alongside." }));
      return;
    }
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.color = MUTED;
    charts[id] = new Chart(el, config);
  }

  const median = (arr) => {
    const a = arr.filter((v) => v != null).sort((x, y) => x - y);
    if (!a.length) return null;
    const m = Math.floor(a.length / 2);
    return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
  };

  function contributions(c, weights) {
    let den = 0;
    FACTORS.forEach((k) => { if (c.components[k] != null) den += weights[k]; });
    const out = {};
    FACTORS.forEach((k) => { out[k] = c.components[k] == null || !den ? 0 : (100 * weights[k] * c.components[k]) / den; });
    return out;
  }

  // ======================================================= profile panel ===
  let ctx = null; // {screening, weights, sorted, onStatus}

  function renderProfile(id) {
    const { sorted, weights } = ctx;
    const idx = sorted.findIndex((c) => c.id === id);
    const c = sorted[idx];
    if (!c) return;
    const p = c.profile || {};
    const ats = c.ats || { score: 0, grade: "", categories: [], top_fixes: [] };
    const ins = c.insights || { strengths: [], concerns: [], questions: [] };
    const contrib = contributions(c, weights);
    const tierKey = c.liveScore >= 75 ? "strong" : c.liveScore >= 55 ? "potential" : "weak";

    const matrix = c.skill_matrix || [];
    const skillRows = matrix.map((s) => `
      <tr>
        <th scope="row">${esc(s.skill)}</th>
        <td>${s.type === "required" ? "Must have" : "Nice to have"}</td>
        <td><span class="ev ev-${s.status}">${STATUS[s.status]}</span></td>
        <td>${s.recent ? "Yes" : s.status === "missing" ? "" : "No"}</td>
      </tr>`).join("");

    const entries = (p.entries || []).map((e) => `
      <li>
        <div class="entry-head"><span class="entry-kind">${e.kind === "project" ? "Project" : "Role"}</span><strong>${esc(e.name)}</strong><span class="entry-val">${pct(e.relevance)}</span></div>
        <div class="meter"><i style="width:${Math.round(e.relevance * 100)}%"></i></div>
        ${e.skills?.length ? `<p class="entry-skills">${e.skills.map((s) => `<span class="hl">${esc(s)}</span>`).join(" ")}</p>` : ""}
        ${e.detail ? `<p class="entry-text">${esc(e.detail)}</p>` : ""}
      </li>`).join("");

    const atsCats = ats.categories.map((cat) => `
      <details class="ats-cat" ${cat.earned < cat.max * 0.8 ? "open" : ""}>
        <summary><span>${esc(cat.label)}</span><span class="ats-pts">${cat.earned} / ${cat.max}</span>
          <span class="meter meter-inline"><i style="width:${(100 * cat.earned) / cat.max}%"></i></span></summary>
        <ul class="checks">${cat.checks.map((k) => `
          <li class="${k.passed ? "pass" : "fail"}">
            <span class="check-icon" aria-hidden="true">${k.passed ? "✓" : "!"}</span>
            <div><strong>${esc(k.label)}</strong> <span class="muted">${k.earned} / ${k.max}</span><br>
            <span>${esc(k.detail)}</span>${k.tip ? `<br><em class="tip">${esc(k.tip)}</em>` : ""}</div>
          </li>`).join("")}</ul>
      </details>`).join("");

    const w = p.writing || {};
    const career = p.career || {};

    $("#profile-body").innerHTML = `
      <header class="pf-head">
        <div class="pf-nav">
          <button type="button" class="btn btn-ghost btn-small" data-nav="${sorted[idx - 1]?.id || ""}" ${idx === 0 ? "disabled" : ""}>Previous</button>
          <span class="muted">${idx + 1} of ${sorted.length}</span>
          <button type="button" class="btn btn-ghost btn-small" data-nav="${sorted[idx + 1]?.id || ""}" ${idx === sorted.length - 1 ? "disabled" : ""}>Next</button>
          <button type="button" class="btn btn-secondary btn-small pf-close" data-close>Close</button>
        </div>
        <div class="pf-title">
          <div>
            <h2 id="profile-title">${esc(c.display_name)}</h2>
            <p class="muted">${[p.seniority, c.years != null ? `${c.years} yrs experience` : null, c.education, c.email].filter(Boolean).map(esc).join(", ")}</p>
            <p class="muted small">File: ${esc(c.filename)}</p>
          </div>
          <dl class="pf-scores">
            <div class="tier-${tierKey}"><dt>Fit score</dt><dd>${c.liveScore.toFixed(0)}</dd><small>${c.liveScore >= 75 ? "Strong match" : c.liveScore >= 55 ? "Potential match" : "Weak match"}</small></div>
            <div><dt>ATS score</dt><dd>${Math.round(ats.score)}</dd><small>${esc(ats.grade)}</small></div>
            <div><dt>Rank</dt><dd>#${idx + 1}</dd><small>${c.percentile != null ? `Beats ${c.percentile}% of pool` : ""}</small></div>
          </dl>
        </div>
        <div class="pf-actions">
          <button type="button" class="btn btn-secondary btn-short" data-status="shortlisted" aria-pressed="${c.status === "shortlisted"}">${c.status === "shortlisted" ? "Shortlisted" : "Shortlist"}</button>
          <button type="button" class="btn btn-ghost btn-reject" data-status="rejected" aria-pressed="${c.status === "rejected"}">${c.status === "rejected" ? "Rejected" : "Reject"}</button>
        </div>
      </header>

      <section class="pf-sec">
        <h3>Verdict</h3>
        <p class="pf-summary">${esc(c.summary)}</p>
        <div class="insight-grid">
          <div><h4>Strengths</h4>${ins.strengths.length ? `<ul>${ins.strengths.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>` : `<p class="muted">No standout strengths found for this role.</p>`}</div>
          <div><h4>Concerns</h4>${ins.concerns.length ? `<ul class="concerns">${ins.concerns.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>` : `<p class="muted">No concerns found.</p>`}</div>
        </div>
      </section>

      <section class="pf-sec pf-two">
        <div>
          <h3>Fit profile</h3>
          <p class="muted small">This candidate (solid) against the median of everyone screened (dashed).</p>
          <div class="chart-box chart-radar"><canvas id="c-radar" aria-label="Radar chart of the six score factors"></canvas></div>
        </div>
        <div>
          <h3>Where the ${c.liveScore.toFixed(0)} points come from</h3>
          <ul class="contrib-list">${FACTORS.map((k) => `
            <li><i class="sw" style="background:${COLOR[k]}"></i><span>${LABELS[k]}</span>
              <span class="muted">${pct(c.components[k])} × ${Math.round(weights[k] * 100)}</span>
              <b>${c.components[k] == null ? "not used" : contrib[k].toFixed(1)}</b></li>`).join("")}</ul>
          <div class="contrib contrib-lg" aria-hidden="true">${FACTORS.map((k) => `<i class="seg" style="width:${contrib[k]}%;background:${COLOR[k]}"></i>`).join("")}</div>
        </div>
      </section>

      <section class="pf-sec">
        <h3>Skills evidence</h3>
        <p class="muted small">“Used in work” means the skill appears inside a role or project. “Listed only” means it's only named, for example in a skills list, so it earns 60% credit.</p>
        ${matrix.length ? `<div class="table-wrap"><table class="pf-table"><thead><tr><th scope="col">Skill</th><th scope="col">Type</th><th scope="col">Evidence</th><th scope="col">In latest role</th></tr></thead><tbody>${skillRows}</tbody></table></div>` : `<p class="muted">No skills were set for this job.</p>`}
        ${c.other_skills?.length ? `<p class="small muted">Also mentions: ${c.other_skills.map(esc).join(", ")}</p>` : ""}
      </section>

      <section class="pf-sec">
        <h3>Career timeline</h3>
        ${timelineHTML(p.roles || [])}
        <p class="small muted">${[
          career.roles ? `${career.roles} role${career.roles > 1 ? "s" : ""}` : null,
          career.avg_tenure_months ? `average ${Math.round(career.avg_tenure_months)} months per completed role` : null,
          career.progression ? "seniority increased over time" : null,
          career.gaps?.length ? `${career.gaps.length} gap${career.gaps.length > 1 ? "s" : ""} of 6+ months` : "no gaps of 6+ months",
        ].filter(Boolean).join(", ")}.</p>
      </section>

      <section class="pf-sec">
        <h3>Most relevant roles and projects</h3>
        <p class="muted small">Each role and project compared with the job description on its own.</p>
        ${entries ? `<ol class="entries">${entries}</ol>` : `<p class="muted">No separate roles or projects could be identified in this resume.</p>`}
      </section>

      <section class="pf-sec">
        <h3>ATS report <span class="muted">${Math.round(ats.score)} / 100, ${esc(ats.grade)}</span></h3>
        <p class="muted small">How well this resume would get through an applicant tracking system for this job. Open a category for each check and how to fix it.</p>
        <div class="ats-cats">${atsCats}</div>
        <p class="small muted">Writing: ${w.bullets || 0} bullet points, ${w.quantified || 0} with numbers, ${w.action_verbs || 0} starting with an action verb. ${p.word_count || 0} words. Sections found: ${(p.sections || []).join(", ") || "none"}.</p>
      </section>

      <section class="pf-sec">
        <h3>Questions to ask in the interview</h3>
        <ol class="questions">${ins.questions.map((q) => `<li>${esc(q)}</li>`).join("")}</ol>
      </section>
    `;

    // Radar: candidate vs pool median
    const med = FACTORS.map((k) => median(sorted.map((x) => x.components[k])));
    chart("c-radar", {
      type: "radar",
      data: {
        labels: FACTORS.map((k) => LABELS[k]),
        datasets: [
          { label: c.display_name, data: FACTORS.map((k) => (c.components[k] == null ? null : Math.round(c.components[k] * 100))),
            borderColor: COLOR.required, backgroundColor: "rgba(37,125,224,.14)", borderWidth: 2, pointRadius: 4, pointBackgroundColor: COLOR.required },
          { label: "Pool median", data: med.map((v) => (v == null ? null : Math.round(v * 100))),
            borderColor: MUTED, borderDash: [5, 4], backgroundColor: "transparent", borderWidth: 2, pointRadius: 3, pointBackgroundColor: MUTED },
        ],
      },
      options: {
        maintainAspectRatio: false, animation: false, layout: { padding: 8 },
        scales: { r: { min: 0, max: 100, ticks: { stepSize: 25, backdropColor: "transparent", font: { size: 10 } }, grid: { color: RULE }, angleLines: { color: RULE }, pointLabels: { color: INK, font: { size: 11, weight: "600" } } } },
        plugins: { legend: { position: "bottom", labels: { boxWidth: 12, color: INK } }, tooltip: { callbacks: { label: (t) => `${t.dataset.label}: ${t.raw}%` } } },
      },
    });
  }

  function timelineHTML(roles) {
    if (!roles.length) return `<p class="muted">No dated roles found.</p>`;
    const start = Math.floor(Math.min(...roles.map((r) => r.start_year)));
    const end = Math.ceil(Math.max(...roles.map((r) => r.end_year)));
    const span = Math.max(1, end - start);
    const ticks = [];
    const step = span > 10 ? 2 : 1;
    for (let y = start; y <= end; y += step) ticks.push(y);
    const rows = [...roles].reverse().map((r) => {
      const left = ((r.start_year - start) / span) * 100;
      const width = Math.max(1.5, ((r.end_year - r.start_year) / span) * 100);
      return `<li>
        <span class="tl-label"><strong>${esc(r.title)}</strong>${r.company ? `<span class="muted">${esc(r.company)}</span>` : ""}</span>
        <span class="tl-track"><i class="tl-bar ${r.current ? "is-current" : ""} tl-${r.seniority.toLowerCase().replace(/[^a-z]/g, "")}" style="left:${left}%;width:${width}%"
          title="${esc(r.title)}: ${esc(r.start)} to ${esc(r.end)} (${r.months} months)"></i></span>
        <span class="tl-dur muted">${r.months >= 12 ? `${(r.months / 12).toFixed(1)} yrs` : `${r.months} mo`}</span>
      </li>`;
    }).join("");
    return `<div class="timeline">
      <ol class="tl-rows">${rows}</ol>
      <div class="tl-axis"><span></span><span class="tl-ticks">${ticks.map((y) => `<i style="left:${((y - start) / span) * 100}%">${y}</i>`).join("")}</span><span></span></div>
    </div>`;
  }

  // Panel events: navigation, close, status
  let lastId = null;
  const show = (id) => { lastId = id; renderProfile(id); };
  document.addEventListener("click", (e) => {
    const dlg = $("#profile");
    if (!dlg?.open) return;
    if (e.target === dlg || e.target.closest("[data-close]")) { dlg.close(); return; }
    const nav = e.target.closest("#profile [data-nav]");
    if (nav && nav.dataset.nav) { show(nav.dataset.nav); dlg.scrollTop = 0; return; }
    const st = e.target.closest("#profile [data-status]");
    if (st && lastId) ctx.onStatus(lastId, st.dataset.status);
  });

  // ===================================================== pool analytics ===
  function renderAnalytics(screening, weights, sorted, onOpen) {
    const req = screening.config?.required_skills || [];
    const n = sorted.length;
    const strong = sorted.filter((c) => c.liveScore >= 75).length;
    const medFit = median(sorted.map((c) => c.liveScore));
    const medAts = median(sorted.map((c) => c.ats?.score));
    const coverage = req.length ? median(sorted.map((c) => c.matched_required.length / req.length)) : null;

    $("#an-kpis").innerHTML = [
      ["Candidates", n],
      ["Strong matches", strong],
      ["Median fit score", medFit == null ? "n/a" : medFit.toFixed(0)],
      ["Median ATS score", medAts == null ? "n/a" : medAts.toFixed(0)],
      ["Median skill coverage", coverage == null ? "n/a" : `${Math.round(coverage * 100)}%`],
    ].map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");

    // 1. Fit score composition (stacked horizontal bars)
    const names = sorted.map((c) => c.display_name);
    const box = $("#an-composition-box");
    box.style.height = `${Math.max(180, 34 * n + 60)}px`;
    chart("an-composition", {
      type: "bar",
      data: {
        labels: names,
        datasets: FACTORS.map((k) => ({
          label: LABELS[k], data: sorted.map((c) => +contributions(c, weights)[k].toFixed(1)),
          backgroundColor: COLOR[k], borderColor: SURFACE, borderWidth: { right: 2 }, borderSkipped: false, barThickness: 16,
        })),
      },
      options: {
        indexAxis: "y", maintainAspectRatio: false, animation: false,
        scales: { x: { stacked: true, min: 0, max: 100, grid: { color: RULE }, title: { display: true, text: "Fit score (points)" } },
                  y: { stacked: true, grid: { display: false }, ticks: { color: INK } } },
        plugins: { legend: { display: false }, tooltip: { mode: "index", intersect: false,
          callbacks: { footer: (items) => `Total: ${items.reduce((a, i) => a + i.raw, 0).toFixed(1)}` } } },
        onClick: (_, els) => { if (els[0]) onOpen(sorted[els[0].index].id); },
      },
    });

    // 2. Fit vs ATS scatter
    chart("an-scatter", {
      type: "scatter",
      data: { datasets: [{ label: "Candidates", data: sorted.map((c) => ({ x: c.liveScore, y: c.ats?.score ?? 0, name: c.display_name, id: c.id })),
        backgroundColor: COLOR.required, borderColor: SURFACE, borderWidth: 2, pointRadius: 7, pointHoverRadius: 9 }] },
      options: {
        maintainAspectRatio: false, animation: false,
        scales: { x: { min: 0, max: 100, title: { display: true, text: "Fit score" }, grid: { color: RULE } },
                  y: { min: 0, max: 100, title: { display: true, text: "ATS score" }, grid: { color: RULE } } },
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: (t) => `${t.raw.name}: fit ${t.raw.x.toFixed(0)}, ATS ${Math.round(t.raw.y)}` } } },
        onClick: (_, els) => { if (els[0]) onOpen(sorted[els[0].index].id); },
      },
      plugins: [{
        id: "quadrants",
        beforeDatasetsDraw(ch) {
          const { ctx: g, chartArea: a, scales: { x, y } } = ch;
          g.save();
          g.strokeStyle = MUTED; g.setLineDash([4, 4]); g.lineWidth = 1;
          g.beginPath(); g.moveTo(x.getPixelForValue(75), a.top); g.lineTo(x.getPixelForValue(75), a.bottom);
          g.moveTo(a.left, y.getPixelForValue(65)); g.lineTo(a.right, y.getPixelForValue(65)); g.stroke();
          g.restore();
        },
        afterDatasetsDraw(ch) {
          const { ctx: g } = ch;
          const meta = ch.getDatasetMeta(0);
          g.save(); g.fillStyle = INK; g.font = "600 11px " + Chart.defaults.font.family;
          meta.data.slice(0, 3).forEach((pt, i) => g.fillText(sorted[i].display_name.split(" ")[0], pt.x + 10, pt.y + 4));
          g.restore();
        },
      }],
    });

    // 3. Skill coverage heatmap (HTML)
    const cell = (c, s) => {
      const m = (c.skill_matrix || []).find((x) => x.skill === s);
      const st = m ? m.status : "missing";
      const glyph = st === "applied" ? "✓" : st === "listed" ? "~" : "–";
      return `<td class="hm hm-${st}" title="${esc(c.display_name)}: ${esc(s)}, ${STATUS[st]}"><span aria-hidden="true">${glyph}</span><span class="sr-only">${STATUS[st]}</span></td>`;
    };
    $("#an-heatmap").innerHTML = req.length ? `
      <table class="heatmap">
        <thead><tr><th scope="col">Candidate</th>${req.map((s) => `<th scope="col"><span>${esc(s)}</span></th>`).join("")}</tr></thead>
        <tbody>${sorted.map((c) => `<tr><th scope="row"><button type="button" class="linklike" data-open="${c.id}">${esc(c.display_name)}</button></th>${req.map((s) => cell(c, s)).join("")}</tr>`).join("")}</tbody>
      </table>` : `<p class="muted">No required skills were set, so there's nothing to map.</p>`;

    // 4. Talent gaps: how many candidates lack each required skill
    const gaps = req.map((s) => ({ s, n: sorted.filter((c) => c.missing_required.includes(s)).length }))
      .filter((g) => g.n > 0).sort((a, b) => b.n - a.n).slice(0, 10);
    const gbox = $("#an-gaps-box");
    gbox.style.height = `${Math.max(140, 30 * gaps.length + 60)}px`;
    if (gaps.length) {
      chart("an-gaps", {
        type: "bar",
        data: { labels: gaps.map((g) => g.s), datasets: [{ label: "Candidates missing it", data: gaps.map((g) => g.n), backgroundColor: "#8A94A3", borderRadius: 4, barThickness: 14 }] },
        options: { indexAxis: "y", maintainAspectRatio: false, animation: false,
          scales: { x: { min: 0, max: n, ticks: { precision: 0 }, grid: { color: RULE }, title: { display: true, text: `Candidates missing the skill (of ${n})` } }, y: { grid: { display: false }, ticks: { color: INK } } },
          plugins: { legend: { display: false } } },
      });
      $("#an-gaps-note").textContent = `Hardest to find: ${gaps[0].s} (${gaps[0].n} of ${n} lack it). Consider whether it's truly required, or plan to train for it.`;
    } else {
      charts["an-gaps"]?.destroy();
      $("#an-gaps-note").textContent = "Every candidate has every required skill.";
    }

    // 5. Table view (sortable): the accessible equivalent of every chart
    renderTable(sorted, onOpen);
  }

  let sortKey = "liveScore", sortDir = -1;
  function renderTable(sorted, onOpen) {
    const cols = [
      ["display_name", "Candidate"], ["liveScore", "Fit"], ["ats", "ATS"],
      ...FACTORS.filter((k) => k !== "ats").map((k) => [k, LABELS[k]]), ["years", "Years"], ["seniority", "Level"],
    ];
    const val = (c, k) => k === "ats" ? c.ats?.score : k === "seniority" ? c.profile?.seniority : k in (c.components || {}) ? c.components[k] : c[k];
    const rows = [...sorted].sort((a, b) => {
      const x = val(a, sortKey), y = val(b, sortKey);
      return (x == null) - (y == null) || (x > y ? 1 : x < y ? -1 : 0) * sortDir;
    });
    $("#an-table").innerHTML = `
      <thead><tr>${cols.map(([k, l]) => `<th scope="col"><button type="button" data-sort="${k}" aria-sort="${sortKey === k ? (sortDir > 0 ? "ascending" : "descending") : "none"}">${l}${sortKey === k ? (sortDir > 0 ? " ▲" : " ▼") : ""}</button></th>`).join("")}</tr></thead>
      <tbody>${rows.map((c) => `<tr>${cols.map(([k]) => {
        const v = val(c, k);
        if (k === "display_name") return `<th scope="row"><button type="button" class="linklike" data-open="${c.id}">${esc(v)}</button></th>`;
        if (k === "liveScore" || k === "ats") return `<td class="num">${v == null ? "" : Math.round(v)}</td>`;
        if (FACTORS.includes(k)) return `<td class="num">${pct(v)}</td>`;
        return `<td>${esc(v ?? "")}</td>`;
      }).join("")}</tr>`).join("")}</tbody>`;
    $("#an-table").onclick = (e) => {
      const b = e.target.closest("[data-sort]");
      if (b) { sortDir = sortKey === b.dataset.sort ? -sortDir : -1; sortKey = b.dataset.sort; renderTable(sorted, onOpen); return; }
      const o = e.target.closest("[data-open]");
      if (o) onOpen(o.dataset.open);
    };
    $("#an-heatmap").onclick = (e) => { const o = e.target.closest("[data-open]"); if (o) onOpen(o.dataset.open); };
  }

  window.TLInsights = {
    FACTORS, LABELS, COLOR,
    openProfile(id, context) { ctx = context; const dlg = $("#profile"); show(id); if (!dlg.open) dlg.showModal(); dlg.scrollTop = 0; },
    refreshProfile(context) { if ($("#profile")?.open && lastId) { ctx = context; renderProfile(lastId); } },
    renderAnalytics,
  };
})();
