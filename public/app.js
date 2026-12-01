"use strict";

const $ = (sel) => document.querySelector(sel);
const STORE_KEY = "brand-assistant:selected";
const MAX_CHARS = 2000;
const STATE_FIELDS = [
  "selected_name", "name_suggestions", "tagline", "alternate_taglines",
  "target_audience", "tone", "positioning", "keywords", "constraints",
];
const STARTERS = [
  "I want a fitness brand for busy professionals",
  "Help me name an eco-friendly kids toy brand",
  "Suggest a tagline for a luxury fashion label",
];

const el = {
  select: $("#brand-select"), newBtn: $("#new-brand-btn"), delBtn: $("#delete-brand-btn"),
  swatch: $("#current-swatch"), log: $("#log"), form: $("#composer"), input: $("#message"),
  send: $("#send-btn"), count: $("#char-count"), dialog: $("#brand-dialog"),
  brandForm: $("#brand-form"), formError: $("#form-error"), createBtn: $("#create-btn"),
  workspace: $(".workspace"), tabVersion: $("#tab-version"),
};

let brands = [];
let current = null;   // { id, name, state, summary }
let busy = false;
let lastFailed = null; // message text of the last failed send

// ---------- API ----------
async function api(path, options = {}) {
  let res;
  try {
    res = await fetch(path, {
      ...options,
      headers: options.body ? { "Content-Type": "application/json" } : undefined,
    });
  } catch {
    throw new Error("Could not reach the server. Check your connection and try again.");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data?.error?.message || `Request failed (${res.status}).`);
  return data;
}

// ---------- helpers ----------
function swatchColor(id) {
  let h = 0;
  for (const c of id || "") h = (h * 31 + c.charCodeAt(0)) % 360;
  return `hsl(${h} 62% 58%)`;
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function inline(s) {
  return s
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
}

/** Minimal, safe markdown: escape first, then headings, lists, paragraphs, bold/italic/code. */
function renderMarkdown(text) {
  const lines = escapeHtml(text).split("\n");
  let html = "", list = null, para = [];
  const flushPara = () => { if (para.length) { html += `<p>${inline(para.join("<br>"))}</p>`; para = []; } };
  const flushList = () => { if (list) { html += `</${list}>`; list = null; } };
  for (const raw of lines) {
    const line = raw.trim();
    const ul = line.match(/^[-*•]\s+(.*)/);
    const ol = line.match(/^\d+[.)]\s+(.*)/);
    const h = line.match(/^#{1,4}\s+(.*)/);
    if (ul || ol) {
      flushPara();
      const type = ul ? "ul" : "ol";
      if (list !== type) { flushList(); html += `<${type}>`; list = type; }
      html += `<li>${inline((ul || ol)[1])}</li>`;
    } else if (h) {
      flushPara(); flushList(); html += `<h4>${inline(h[1])}</h4>`;
    } else if (!line) {
      flushPara(); flushList();
    } else {
      flushList(); para.push(line);
    }
  }
  flushPara(); flushList();
  return html;
}

function scrollToEnd() { el.log.scrollTop = el.log.scrollHeight; }

// ---------- chat log ----------
function addMessage(role, content) {
  el.log.querySelector(".empty")?.remove();
  const row = document.createElement("div");
  row.className = `msg ${role}`;
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  if (role === "assistant") bubble.innerHTML = renderMarkdown(content);
  else bubble.textContent = content;
  row.append(bubble);
  el.log.append(row);
  scrollToEnd();
}

function showTyping(on) {
  el.log.querySelector(".typing")?.remove();
  if (!on) return;
  const row = document.createElement("div");
  row.className = "msg assistant typing";
  row.setAttribute("aria-label", "Assistant is writing");
  row.innerHTML = '<div class="bubble"><i></i><i></i><i></i></div>';
  el.log.append(row);
  scrollToEnd();
}

function showError(message) {
  el.log.querySelector(".error-row")?.remove();
  const row = document.createElement("div");
  row.className = "error-row";
  row.setAttribute("role", "alert");
  const text = document.createElement("span");
  text.textContent = message;
  row.append(text);
  if (lastFailed) {
    const retry = document.createElement("button");
    retry.className = "btn"; retry.type = "button"; retry.textContent = "Try again";
    retry.addEventListener("click", () => { row.remove(); send(lastFailed, true); });
    row.append(retry);
  }
  el.log.append(row);
  scrollToEnd();
}

function renderEmpty() {
  el.log.innerHTML = "";
  const box = document.createElement("div");
  box.className = "empty";
  if (!current) {
    box.innerHTML = `<h2>Start with one brand.</h2>
      <p>Create a brand, then describe the idea. The assistant suggests names, a tagline and an audience, and remembers every refinement for that brand only.</p>`;
    const btn = document.createElement("button");
    btn.className = "btn primary"; btn.type = "button"; btn.textContent = "Create your first brand";
    btn.addEventListener("click", openDialog);
    box.append(btn);
  } else {
    box.innerHTML = `<h2></h2><p>Describe the idea, the audience or the feeling you want. Then refine with short follow-ups like “make it more premium”.</p>`;
    box.querySelector("h2").textContent = current.name;
    const starters = document.createElement("div");
    starters.className = "starters";
    for (const s of STARTERS) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "starter"; b.textContent = s;
      b.addEventListener("click", () => send(s));
      starters.append(b);
    }
    box.append(starters);
  }
  el.log.append(box);
}

// ---------- brand sheet ----------
function setField(field, value, changed) {
  const node = document.getElementById(`f-${field}`);
  node.innerHTML = "";
  node.classList.remove("marked", "unset");
  const empty = value == null || value === "" || (Array.isArray(value) && value.length === 0);
  if (field === "selected_name") {
    node.textContent = empty ? "Not set yet" : value;
    node.classList.toggle("unset", empty);
  } else if (empty) {
    if (field !== "alternate_taglines") {
      const s = document.createElement("span");
      s.className = "unset-text"; s.textContent = "Not set yet";
      node.append(s);
    }
  } else if (field === "alternate_taglines") {
    for (const v of value) { const d = document.createElement("span"); d.textContent = `or “${v}”`; node.append(d); }
  } else if (Array.isArray(value)) {
    for (const v of value) { const c = document.createElement("span"); c.className = "chip"; c.textContent = v; node.append(c); }
  } else {
    node.textContent = value;
  }
  if (changed && !empty) { void node.offsetWidth; node.classList.add("marked"); }
}

function renderSheet(state, previous) {
  const s = state || {};
  for (const f of STATE_FIELDS) {
    const changed = previous && JSON.stringify(previous[f]) !== JSON.stringify(s[f]);
    setField(f, s[f], changed);
  }
  const v = s.version ? `v${s.version}` : "";
  $("#sheet-version").textContent = v;
  el.tabVersion.textContent = v ? `(${v})` : "";
  $("#sheet-label").textContent = current ? current.name : "No brand selected";
  const color = current ? swatchColor(current.id) : "";
  $("#sheet-swatch").style.background = color;
  el.swatch.style.background = color;
  $("#sheet-summary").textContent = current?.summary || "Older messages are summarised here once the conversation gets long.";
}

// ---------- brands ----------
function renderSelect() {
  el.select.innerHTML = "";
  if (!brands.length) {
    el.select.append(new Option("No brands yet", ""));
    el.select.disabled = true;
    return;
  }
  for (const b of brands) {
    const label = b.selected_name && b.selected_name !== b.name ? `${b.name} (${b.selected_name})` : b.name;
    el.select.append(new Option(label, b.id));
  }
  el.select.disabled = busy;
  if (current) el.select.value = current.id;
}

function setControls() {
  const has = Boolean(current);
  el.input.disabled = !has || busy;
  el.send.disabled = !has || busy || !el.input.value.trim() || el.input.value.length > MAX_CHARS;
  el.delBtn.disabled = !has || busy;
  el.select.disabled = busy || !brands.length;
}

async function loadBrands() {
  brands = await api("/brands");
  renderSelect();
}

async function selectBrand(id) {
  if (!id) { current = null; localStorage.removeItem(STORE_KEY); renderEmpty(); renderSheet(null); setControls(); return; }
  localStorage.setItem(STORE_KEY, id);
  el.log.innerHTML = "";
  showTyping(true);
  try {
    const ctx = await api(`/brands/${id}/context?limit=100`);
    current = { id: ctx.brand_id, name: ctx.name, state: ctx.state, summary: ctx.summary };
    el.log.innerHTML = "";
    if (!ctx.recent_messages.length) renderEmpty();
    for (const m of ctx.recent_messages) addMessage(m.role, m.content);
    renderSheet(ctx.state);
    renderSelect();
  } catch (err) {
    showTyping(false);
    showError(err.message);
  }
  setControls();
  el.input.focus();
}

// ---------- chat ----------
async function send(text, isRetry = false) {
  const message = text.trim();
  if (!message || !current || busy) return;
  busy = true;
  lastFailed = null;
  el.log.querySelector(".error-row")?.remove();
  if (!isRetry) addMessage("user", message);
  if (text === el.input.value) { el.input.value = ""; autosize(); }
  showTyping(true);
  setControls();
  const brandId = current.id;
  try {
    const res = await api("/chat", { method: "POST", body: JSON.stringify({ brand_id: brandId, message }) });
    if (current?.id !== brandId) return; // user switched away; the turn is saved on that brand
    showTyping(false);
    addMessage("assistant", res.response);
    const previous = current.state;
    current.state = res.state;
    renderSheet(res.state, previous);
    const item = brands.find((b) => b.id === brandId);
    if (item) { item.selected_name = res.state.selected_name; brands = [item, ...brands.filter((b) => b !== item)]; }
    renderSelect();
  } catch (err) {
    showTyping(false);
    lastFailed = message;
    showError(err.message);
  } finally {
    busy = false;
    setControls();
  }
}

function autosize() {
  el.input.style.height = "auto";
  el.input.style.height = `${Math.min(el.input.scrollHeight, 200)}px`;
  const n = el.input.value.length;
  el.count.textContent = n > MAX_CHARS - 200 ? `${n} / ${MAX_CHARS}` : "Enter to send, Shift+Enter for a new line";
  el.count.classList.toggle("over", n > MAX_CHARS);
}

// ---------- dialog ----------
function openDialog() {
  el.brandForm.reset();
  el.formError.textContent = "";
  el.dialog.showModal();
  $("#brand-name").focus();
}

el.brandForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = $("#brand-name").value.trim();
  const description = $("#brand-desc").value.trim() || null;
  if (!name) { el.formError.textContent = "Enter a working name for the brand."; return; }
  el.createBtn.disabled = true;
  try {
    const brand = await api("/brands", { method: "POST", body: JSON.stringify({ name, description }) });
    el.dialog.close();
    await loadBrands();
    await selectBrand(brand.id);
  } catch (err) {
    el.formError.textContent = err.message;
  } finally {
    el.createBtn.disabled = false;
  }
});
$("#cancel-dialog").addEventListener("click", () => el.dialog.close());

// ---------- events ----------
el.newBtn.addEventListener("click", openDialog);
el.select.addEventListener("change", () => selectBrand(el.select.value));
el.delBtn.addEventListener("click", async () => {
  if (!current || !confirm(`Delete “${current.name}” and its whole conversation? This cannot be undone.`)) return;
  try {
    await api(`/brands/${current.id}`, { method: "DELETE" });
    current = null;
    await loadBrands();
    await selectBrand(brands[0]?.id);
  } catch (err) {
    showError(err.message);
  }
});
el.form.addEventListener("submit", (e) => { e.preventDefault(); send(el.input.value); });
el.input.addEventListener("input", () => { autosize(); setControls(); });
el.input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(el.input.value); }
});
document.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => {
  el.workspace.dataset.view = tab.dataset.view;
  document.querySelectorAll(".tab").forEach((t) => {
    const on = t === tab;
    t.classList.toggle("active", on);
    t.setAttribute("aria-pressed", String(on));
  });
}));

// ---------- boot ----------
(async function init() {
  try {
    await loadBrands();
    const saved = localStorage.getItem(STORE_KEY);
    const start = brands.find((b) => b.id === saved)?.id || brands[0]?.id;
    await selectBrand(start);
  } catch (err) {
    renderEmpty();
    showError(err.message);
  }
})();
