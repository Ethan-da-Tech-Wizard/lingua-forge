/* LinguaForge zero-build offline frontend */

const state = {
  uiLang: "en",
  targetLang: "en",
  uiStrings: {},
  ws: null,
  room: null,
};

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json();
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// --- Tabs & Theme ---
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

document.getElementById("themeToggle").addEventListener("click", () => {
  document.body.classList.toggle("theme-light");
});

// --- Meta & Universal UI Language Switching ---
async function loadMeta() {
  const meta = await api(`/api/meta?ui_lang=${encodeURIComponent(state.uiLang)}`);
  state.uiStrings = meta.ui_strings || {};

  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (state.uiStrings[key]) {
      el.textContent = state.uiStrings[key];
    }
  });

  const stats = meta.dictionary_stats || {};
  const pairs = (meta.translation_pairs || []).map((p) => `${p.from}→${p.to}`).join(", ");
  document.getElementById("dictStatsBadge").textContent =
    `${(stats.entries || 0).toLocaleString()} entries | Offline MT: ${pairs || "dictionary-fallback"}`;
}

document.getElementById("uiLangSelect").addEventListener("change", async (e) => {
  state.uiLang = e.target.value;
  await loadMeta();
  await loadGrammarLaws();
});

document.getElementById("targetLangSelect").addEventListener("change", (e) => {
  state.targetLang = e.target.value;
  document.getElementById("txToLang").value = state.targetLang;
});

// --- Live Phonetic Hindi Sandbox ---
let imeTimer = null;
document.getElementById("imeInput").addEventListener("input", (e) => {
  clearTimeout(imeTimer);
  const val = e.target.value;
  imeTimer = setTimeout(async () => {
    if (!val.trim()) {
      document.getElementById("imeOutput").textContent = "नमस्ते...";
      return;
    }
    const res = await api("/api/transliterate", {
      method: "POST",
      body: JSON.stringify({ text: val, direction: "latin_to_deva" }),
    });
    document.getElementById("imeOutput").textContent = res.output;
  }, 80);
});

// --- 1-Hour Crash Course ---
async function loadCourse() {
  const course = await api("/api/courses/en_to_hi");
  document.getElementById("courseAudience").textContent = course.audience_label;
  document.getElementById("courseTitle").textContent = course.title;
  document.getElementById("courseSubtitle").textContent = course.subtitle;

  const container = document.getElementById("courseModules");
  container.innerHTML = "";

  for (const mod of course.modules) {
    const card = document.createElement("div");
    card.className = "card";

    let sectionsHtml = "";
    for (const sec of mod.sections || []) {
      let tableHtml = "";
      if (sec.table && sec.table.length) {
        const [head, ...rows] = sec.table;
        tableHtml = `<table><thead><tr>${head.map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead><tbody>` +
          rows.map((r) => `<tr>${r.map((c) => `<td>${escapeHtml(c)}</td>`).join("")}</tr>`).join("") +
          `</tbody></table>`;
      }
      sectionsHtml += `
        <div class="subcard">
          <h3>${escapeHtml(sec.heading)}</h3>
          <p>${escapeHtml(sec.body)}</p>
          ${tableHtml}
        </div>`;
    }

    let drillsHtml = "";
    if (mod.drills && mod.drills.length) {
      drillsHtml = `<h3>Interactive Typing Drills</h3>` + mod.drills.map((d, idx) => `
        <div class="drill-box">
          <strong>${escapeHtml(d.prompt)}</strong>
          <span class="hint">Target: <span class="deva-big">${escapeHtml(d.expected_deva)}</span> (hint: <code>${escapeHtml(d.hint_latin)}</code>)</span>
          <input type="text" class="drill-input" data-expected="${escapeHtml(d.expected_deva)}" placeholder="Type phonetically here..." />
          <div class="drill-status hint" id="drill-${mod.id}-${idx}">Live Devanagari preview will appear here...</div>
        </div>
      `).join("");
    }

    card.innerHTML = `
      <div class="row-between">
        <h2>${escapeHtml(mod.title)}</h2>
        <span class="badge badge-info">${escapeHtml(mod.time_range)}</span>
      </div>
      <p class="hint"><strong>Goal:</strong> ${escapeHtml(mod.goal)}</p>
      ${sectionsHtml}
      ${drillsHtml}
    `;
    container.appendChild(card);
  }

  container.querySelectorAll(".drill-input").forEach((inp) => {
    inp.addEventListener("input", async () => {
      const expected = inp.dataset.expected;
      const statusEl = inp.nextElementSibling;
      const val = inp.value.trim();
      if (!val) {
        statusEl.textContent = "Type phonetically to convert to Devanagari...";
        statusEl.className = "drill-status hint";
        return;
      }
      const res = await api("/api/transliterate", {
        method: "POST",
        body: JSON.stringify({ text: val, direction: "latin_to_deva" }),
      });
      const norm = (s) => s.replace(/[।.?!\s]+$/g, "").trim();
      if (norm(res.output) === norm(expected)) {
        statusEl.innerHTML = `<span class="badge badge-ok">EXACT MATCH</span> <span class="deva-big">${escapeHtml(res.output)}</span>`;
      } else {
        statusEl.innerHTML = `Live: <span class="deva-big">${escapeHtml(res.output)}</span>`;
      }
    });
  });
}

// --- Offline Translator & Dictionary ---
document.getElementById("swapTxBtn").addEventListener("click", () => {
  const fromEl = document.getElementById("txFromLang");
  const toEl = document.getElementById("txToLang");
  const tmp = fromEl.value;
  fromEl.value = toEl.value;
  toEl.value = tmp;
});

document.getElementById("txBtn").addEventListener("click", async () => {
  const text = document.getElementById("txInput").value.trim();
  if (!text) return;
  const source_lang = document.getElementById("txFromLang").value;
  const target_lang = document.getElementById("txToLang").value;
  const res = await api("/api/translate", {
    method: "POST",
    body: JSON.stringify({ text, source_lang, target_lang }),
  });
  const box = document.getElementById("txResult");
  box.classList.remove("hidden");

  const breakdownHtml = (res.word_breakdown || []).length
    ? `<div class="slot-chips">${res.word_breakdown
        .map((w) => `<span class="chip"><strong>${escapeHtml(w.lemma)}</strong> (${escapeHtml(w.transliteration || w.pos)}): ${escapeHtml((w.glosses || []).join(", ") || "—")}</span>`)
        .join("")}</div>`
    : "";

  box.innerHTML = `
    <div class="row-between">
      <span class="badge badge-ok">${escapeHtml(res.engine)}</span>
    </div>
    <div class="deva-big">${escapeHtml(res.translated_text)}</div>
    ${res.transliteration ? `<div class="hint">Phonetic: <strong>${escapeHtml(res.transliteration)}</strong></div>` : ""}
    ${breakdownHtml}
  `;
});

async function runDictSearch() {
  const q = document.getElementById("dictQuery").value.trim();
  if (!q) return;
  const res = await api(`/api/dictionary/search?q=${encodeURIComponent(q)}&limit=20`);
  const list = document.getElementById("dictResults");
  if (!res.results.length) {
    list.innerHTML = `<p class="hint">No entries found for "${escapeHtml(q)}".</p>`;
    return;
  }
  list.innerHTML = res.results
    .map((e) => {
      const morph = Object.entries(e.morph || {})
        .map(([k, v]) => `${k}: ${v}`)
        .join(" | ");
      return `
      <div class="subcard">
        <div class="row-between">
          <div>
            <span class="deva-big">${escapeHtml(e.lemma)}</span>
            <strong> (${escapeHtml(e.transliteration)})</strong>
            ${e.ipa ? `<span class="hint">${escapeHtml(e.ipa)}</span>` : ""}
          </div>
          <span class="badge badge-info">${escapeHtml(e.pos)}</span>
        </div>
        <div><strong>Meanings:</strong> ${escapeHtml((e.glosses || []).join("; "))}</div>
        ${morph ? `<div class="hint">Grammar: ${escapeHtml(morph)}</div>` : ""}
      </div>`;
    })
    .join("");
}

document.getElementById("dictSearchBtn").addEventListener("click", runDictSearch);
document.getElementById("dictQuery").addEventListener("keydown", (e) => {
  if (e.key === "Enter") runDictSearch();
});

// --- Grammar Laws & Deterministic Checker ---
async function loadGrammarLaws() {
  const targetLang = document.getElementById("lawsTargetLang").value;
  const res = await api(`/api/grammar/laws?target_lang=${encodeURIComponent(targetLang)}&ui_lang=${encodeURIComponent(state.uiLang)}`);
  const list = document.getElementById("lawsList");
  list.innerHTML = res.laws
    .map(
      (law) => `
      <div class="subcard">
        <div class="row-between">
          <h3>${escapeHtml(law.title)}</h3>
          <span class="badge badge-info">${escapeHtml(law.id)}</span>
        </div>
        <div><strong>Pattern:</strong> <code>${escapeHtml(law.pattern)}</code></div>
        <p>${escapeHtml(law.explanation)}</p>
        ${(law.examples || [])
          .map(
            (ex) => `
          <div class="chip">
            <strong>${escapeHtml(ex.surface)}</strong>
            ${ex.transliteration ? ` — <em>${escapeHtml(ex.transliteration)}</em>` : ""}
            ${ex.translation ? ` → ${escapeHtml(ex.translation)}` : ""}
          </div>`
          )
          .join("")}
      </div>`
    )
    .join("");
}

document.getElementById("lawsTargetLang").addEventListener("change", loadGrammarLaws);

document.getElementById("validateBtn").addEventListener("click", async () => {
  const text = document.getElementById("grammarInput").value.trim();
  if (!text) return;
  const lang_code = document.getElementById("checkLangSelect").value;
  const res = await api("/api/grammar/validate", {
    method: "POST",
    body: JSON.stringify({ text, lang_code, ui_lang: state.uiLang }),
  });
  const box = document.getElementById("validateResult");
  box.classList.remove("hidden");

  const verdictBadge = res.valid
    ? `<span class="badge badge-ok">${escapeHtml(state.uiStrings["verdict.valid"] || "GRAMMATICALLY VALID")}</span>`
    : `<span class="badge badge-err">${escapeHtml(state.uiStrings["verdict.invalid"] || "STRUCTURE ISSUE DETECTED")}</span>`;

  const diagsHtml = (res.diagnostics || [])
    .map(
      (d) => `
      <div class="subcard">
        <div class="row-between">
          <strong>${escapeHtml(d.law_title)}</strong>
          <span class="badge ${d.severity === "error" ? "badge-err" : "badge-info"}">${escapeHtml(d.law_id)}</span>
        </div>
        <div><strong>Issue:</strong> ${escapeHtml(d.issue)}</div>
        <div><strong>Fix:</strong> ${escapeHtml(d.fix_hint)}</div>
        <div class="hint">${escapeHtml(d.law_explanation)}</div>
      </div>`
    )
    .join("");

  box.innerHTML = `
    ${verdictBadge}
    <div><strong>Checked:</strong> <span class="deva-big">${escapeHtml(res.normalized_input)}</span> ${res.transliteration ? `(${escapeHtml(res.transliteration)})` : ""}</div>
    <div><strong>Deterministic Valid Structure:</strong> <span class="deva-big">${escapeHtml(res.suggested_fix)}</span> ${res.suggested_fix_transliteration ? `(${escapeHtml(res.suggested_fix_transliteration)})` : ""}</div>
    ${diagsHtml}
  `;
});

// --- Deterministic Sentence Builder ---
const BUILDER_PRESETS = {
  hi: {
    subjects: [
      ["मैं", "मैं (I)"],
      ["तुम", "तुम (you - informal)"],
      ["आप", "आप (you - formal)"],
      ["हम", "हम (we)"],
      ["वह", "वह (he/she)"],
      ["वे", "वे (they)"],
    ],
    verbs: [
      ["पी", "पीना (drink)"],
      ["खा", "खाना (eat)"],
      ["पढ़", "पढ़ना (read)"],
      ["लिख", "लिखना (write)"],
      ["बोल", "बोलना (speak)"],
      ["सीख", "सीखना (learn)"],
      ["जा", "जाना (go)"],
    ],
    defaultObj: "पानी",
  },
  en: {
    subjects: [
      ["I", "I"],
      ["You", "You"],
      ["He", "He"],
      ["She", "She"],
      ["We", "We"],
      ["They", "They"],
    ],
    verbs: [
      ["drink", "drink"],
      ["eat", "eat"],
      ["read", "read"],
      ["write", "write"],
      ["speak", "speak"],
      ["learn", "learn"],
      ["like", "like"],
    ],
    defaultObj: "water",
  },
};

function populateBuilderSlots() {
  const lang = document.getElementById("bLang").value;
  const preset = BUILDER_PRESETS[lang];
  const sEl = document.getElementById("bSubject");
  const vEl = document.getElementById("bVerb");
  sEl.innerHTML = preset.subjects.map(([v, l]) => `<option value="${v}">${l}</option>`).join("");
  vEl.innerHTML = preset.verbs.map(([v, l]) => `<option value="${v}">${l}</option>`).join("");
  document.getElementById("bObj").value = preset.defaultObj;
}

document.getElementById("bLang").addEventListener("change", populateBuilderSlots);

document.getElementById("buildBtn").addEventListener("click", async () => {
  const payload = {
    lang_code: document.getElementById("bLang").value,
    subject: document.getElementById("bSubject").value,
    obj: document.getElementById("bObj").value,
    verb_stem: document.getElementById("bVerb").value,
    tense: document.getElementById("bTense").value,
    gender: document.getElementById("bGender").value,
    polarity: document.getElementById("bPolarity").value,
    is_question: document.getElementById("bQuestion").checked,
    ui_lang: state.uiLang,
  };
  const res = await api("/api/grammar/build", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  const box = document.getElementById("buildResult");
  box.classList.remove("hidden");

  const slotsHtml = (res.slots || [])
    .map((s) => `<span class="chip"><strong>${escapeHtml(s.role)}:</strong> ${escapeHtml(s.value)}</span>`)
    .join("");
  const lawsHtml = (res.laws_applied || [])
    .filter(Boolean)
    .map((l) => `<span class="badge badge-info">${escapeHtml(l.title)}</span>`)
    .join(" ");

  box.innerHTML = `
    <span class="badge badge-ok">GUARANTEED VALID STRUCTURE</span>
    <div class="deva-big">${escapeHtml(res.sentence)}</div>
    ${res.transliteration ? `<div>Phonetic: <strong>${escapeHtml(res.transliteration)}</strong></div>` : ""}
    <div>Translation: <strong>${escapeHtml(res.translation)}</strong> ${res.translation_transliteration ? `(${escapeHtml(res.translation_transliteration)})` : ""}</div>
    <div class="slot-chips">${slotsHtml}</div>
    <div class="row-wrap gap-sm">${lawsHtml}</div>
  `;
});

// --- Bilingual Chat Mode A: Same-Device ---
async function sendLocalChat(who) {
  const isA = who === "A";
  const inputEl = document.getElementById(isA ? "localInputA" : "localInputB");
  const text = inputEl.value.trim();
  if (!text) return;
  inputEl.value = "";

  const srcLang = document.getElementById(isA ? "localLangA" : "localLangB").value;
  const dstLang = document.getElementById(isA ? "localLangB" : "localLangA").value;

  const res = await api("/api/translate", {
    method: "POST",
    body: JSON.stringify({ text, source_lang: srcLang, target_lang: dstLang }),
  });

  const log = document.getElementById("localChatLog");
  const bubble = document.createElement("div");
  bubble.className = `msg-bubble ${isA ? "msg-self" : ""}`;
  bubble.innerHTML = `
    <div class="row-between">
      <strong>${isA ? "Person A" : "Person B"} (${escapeHtml(srcLang)} → ${escapeHtml(dstLang)})</strong>
      <span class="badge badge-info">${escapeHtml(res.engine)}</span>
    </div>
    <div>Original: ${escapeHtml(res.normalized_source || text)}</div>
    <div class="deva-big">${escapeHtml(res.translated_text)}</div>
    ${res.transliteration ? `<div class="hint">${escapeHtml(res.transliteration)}</div>` : ""}
  `;
  log.appendChild(bubble);
  log.scrollTop = log.scrollHeight;
}

document.getElementById("localSendA").addEventListener("click", () => sendLocalChat("A"));
document.getElementById("localSendB").addEventListener("click", () => sendLocalChat("B"));
document.getElementById("localInputA").addEventListener("keydown", (e) => { if (e.key === "Enter") sendLocalChat("A"); });
document.getElementById("localInputB").addEventListener("keydown", (e) => { if (e.key === "Enter") sendLocalChat("B"); });

// --- Bilingual Chat Mode B: 1-Use Key Ephemeral WebSocket Room ---
function connectRoomWs(roomInfo) {
  state.room = roomInfo;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const wsUrl = `${proto}://${location.host}/ws/chat/${encodeURIComponent(roomInfo.room_id)}?token=${encodeURIComponent(roomInfo.session_token)}`;
  if (state.ws) state.ws.close();
  const ws = new WebSocket(wsUrl);
  state.ws = ws;

  const banner = document.getElementById("roomBanner");
  const log = document.getElementById("wsChatLog");
  const sendBar = document.getElementById("wsSendBar");
  banner.classList.remove("hidden");
  log.classList.remove("hidden");
  sendBar.classList.remove("hidden");
  log.innerHTML = "";

  if (roomInfo.join_key) {
    banner.innerHTML = `
      <span class="badge badge-ok">EPHEMERAL ROOM ACTIVE (RAM-ONLY)</span>
      <div>Share this <strong>1-Use Join Key</strong> with your partner: <code class="deva-big">${escapeHtml(roomInfo.join_key)}</code></div>
      <div class="hint">Key will burn permanently the instant they join.</div>
    `;
  } else {
    banner.innerHTML = `<span class="badge badge-ok">JOINED — 1-USE KEY PERMANENTLY BURNED</span>`;
  }

  ws.onmessage = (ev) => {
    const data = JSON.parse(ev.data);
    const item = document.createElement("div");
    if (data.type === "system") {
      item.className = "hint";
      item.textContent = `[System] ${data.message}`;
      if (data.key_burned) {
        banner.innerHTML = `<span class="badge badge-ok">CONNECTED (2/2) — 1-USE KEY BURNED PERMANENTLY</span>`;
      }
    } else {
      item.className = `msg-bubble ${data.from_self ? "msg-self" : ""}`;
      item.innerHTML = `
        <strong>${escapeHtml(data.sender_name)} (${escapeHtml(data.sender_lang)})</strong>
        <div class="deva-big">${escapeHtml(data.translated_text)}</div>
        ${data.transliteration ? `<div class="hint">${escapeHtml(data.transliteration)}</div>` : ""}
        ${!data.from_self ? `<div class="hint">Original: ${escapeHtml(data.original_text)}</div>` : ""}
      `;
    }
    log.appendChild(item);
    log.scrollTop = log.scrollHeight;
  };
}

document.getElementById("createRoomBtn").addEventListener("click", async () => {
  const res = await api("/api/chat/rooms", {
    method: "POST",
    body: JSON.stringify({
      host_name: document.getElementById("hostName").value,
      host_lang: document.getElementById("hostLang").value,
    }),
  });
  connectRoomWs(res);
});

document.getElementById("joinRoomBtn").addEventListener("click", async () => {
  try {
    const res = await api("/api/chat/rooms/join", {
      method: "POST",
      body: JSON.stringify({
        join_key: document.getElementById("joinKeyInput").value,
        guest_name: document.getElementById("guestName").value,
        guest_lang: document.getElementById("guestLang").value,
      }),
    });
    connectRoomWs(res);
  } catch (err) {
    alert(err.message);
  }
});

function sendWsMessage() {
  const inp = document.getElementById("wsMsgInput");
  const text = inp.value.trim();
  if (!text || !state.ws || state.ws.readyState !== WebSocket.OPEN) return;
  state.ws.send(JSON.stringify({ text, lang: state.room.lang }));
  inp.value = "";
}

document.getElementById("wsSendBtn").addEventListener("click", sendWsMessage);
document.getElementById("wsMsgInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") sendWsMessage();
});

// --- Init ---
(async () => {
  populateBuilderSlots();
  await loadMeta();
  await loadCourse();
  await loadGrammarLaws();
})();
