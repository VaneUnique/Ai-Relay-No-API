/* Renderer: state, relay events, transcript, history, settings. */

"use strict";

const SENDERS = {
  user: { label: "User", short: "U" },
  orchestrator: { label: "Orchestrator", short: "OR" },
  gemini_hydrogen: { label: "Gemini Hydrogen", short: "H2" },
  gpt_free: { label: "GPT Free", short: "GPT" },
  gemini_neon: { label: "Gemini Neon", short: "Ne" },
};

const FALLBACK_MODES = [
  {
    id: "standard",
    label: "Standard",
    stages: [
      { sender: "gemini_hydrogen", role: "draft", label: "Gemini Hydrogen", title: "Initial answer" },
      { sender: "gpt_free", role: "final", label: "GPT Free", title: "Review and final answer" },
    ],
  },
  {
    id: "advanced",
    label: "Advanced",
    stages: [
      { sender: "gemini_hydrogen", role: "draft", label: "Gemini Hydrogen", title: "Initial answer" },
      { sender: "gpt_free", role: "critique", label: "GPT Free", title: "Independent critique" },
      { sender: "gemini_neon", role: "final", label: "Gemini Neon", title: "Final synthesis" },
    ],
  },
  {
    id: "full_debate",
    label: "Full Debate",
    stages: [
      { sender: "gemini_hydrogen", role: "draft", label: "Gemini Hydrogen", title: "Initial answer" },
      { sender: "gemini_neon", role: "review", label: "Gemini Neon", title: "Advanced review" },
      { sender: "gpt_free", role: "critique", label: "GPT Free", title: "Independent critique" },
      { sender: "gemini_neon", role: "final", label: "Gemini Neon", title: "Final synthesis" },
    ],
  },
];

const CHAT_MODE = { id: "chat", label: "Chat", stages: [] };

const CHAT_STATUS_LABELS = {
  agree: "Agree",
  disagree: "Disagree",
  revise: "Revise",
  needs_information: "Needs info",
  complete: "Complete",
  failed: "Failed",
};

const DEFAULT_CHAT_PARTICIPANTS = ["gemini_hydrogen", "gpt_free", "gemini_neon"];

const $ = (id) => document.getElementById(id);
const ui = {
  history: $("history"),
  transcript: $("transcript"),
  empty: $("empty-state"),
  emptyTitle: $("empty-title"),
  emptyCopy: $("empty-copy"),
  modeCards: $("mode-cards"),
  modeSwitch: $("mode-switch"),
  appModeSwitch: $("app-mode-switch"),
  chatBar: $("chat-bar"),
  chatParticipants: $("chat-participants"),
  chatRounds: $("chat-rounds"),
  chatConsensus: $("chat-consensus-toggle"),
  consensusPill: $("consensus-pill"),
  prompt: $("prompt"),
  send: $("send-button"),
  stop: $("stop-button"),
  attach: $("attach-button"),
  attachments: $("attachments"),
  reuse: $("reuse-chat"),
  title: $("conversation-title"),
  meta: $("conversation-meta"),
  progress: $("progress"),
  progressFill: $("progress-fill"),
  pipeline: $("pipeline-hint"),
  engine: $("engine-badge"),
  focusBanner: $("focus-banner"),
  focusTitle: $("focus-title"),
  focusText: $("focus-text"),
  focusButton: $("focus-button"),
  errorBanner: $("error-banner"),
  errorText: $("error-text"),
  settings: $("settings-overlay"),
  toasts: $("toasts"),
  health: $("model-health"),
};

const S = {
  engine: "starting",
  busy: false,
  settings: {},
  modes: FALLBACK_MODES,
  mapping: {},
  discovered: [],
  appMode: "relay",
  chatParticipants: [...DEFAULT_CHAT_PARTICIPANTS],
  chatOptions: [],
  chatMaxRounds: 3,
  chatMaxSeconds: 600,
  chatStopOnConsensus: true,
  chatRounds: 0,
  chatRoundsLimit: 3,
  chatStatuses: {},
  chatConsensus: false,
  chatSummary: "",
  conversationId: null,
  renderedConversationId: null,
  conversationTitle: null,
  history: [],
  stages: [],
  cards: new Map(),
  attachments: [],
  activeStage: null,
  attachedConversation: null,
  lastFocus: null,
  notifications: true,
  minimizeToTray: true,
  sounds: true,
  backgroundMode: false,
  booted: false,
};

/* ------------------------------------------------------------------ utils */

const escapeHtml = (s) =>
  String(s).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );

function inlineMarkdown(escaped) {
  return escaped
    .replace(/`([^`\n]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
    .replace(
      /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
      '<a href="$2" target="_blank" rel="noreferrer">$1</a>'
    );
}

function renderMarkdown(source) {
  const text = String(source || "").replace(/\r\n?/g, "\n");
  const lines = text.split("\n");
  let html = "";
  let inCode = false;
  let codeLines = [];
  let list = null;
  let para = [];

  const flushPara = () => {
    if (para.length) {
      html += `<p>${inlineMarkdown(escapeHtml(para.join(" ")))}</p>`;
      para = [];
    }
  };
  const flushList = () => {
    if (list) {
      html += `</${list}>`;
      list = null;
    }
  };

  for (const line of lines) {
    if (/^\s*```/.test(line)) {
      if (!inCode) {
        flushPara();
        flushList();
        inCode = true;
        codeLines = [];
      } else {
        html += `<pre><code>${escapeHtml(codeLines.join("\n"))}</code></pre>`;
        inCode = false;
      }
      continue;
    }
    if (inCode) {
      codeLines.push(line);
      continue;
    }
    if (!line.trim()) {
      flushPara();
      flushList();
      continue;
    }
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    if (heading) {
      flushPara();
      flushList();
      const level = Math.min(4, heading[1].length);
      html += `<h${level}>${inlineMarkdown(escapeHtml(heading[2]))}</h${level}>`;
      continue;
    }
    if (/^\s*[-*+]\s+/.test(line)) {
      flushPara();
      if (list !== "ul") {
        flushList();
        html += "<ul>";
        list = "ul";
      }
      html += `<li>${inlineMarkdown(escapeHtml(line.replace(/^\s*[-*+]\s+/, "")))}</li>`;
      continue;
    }
    if (/^\s*\d+[.)]\s+/.test(line)) {
      flushPara();
      if (list !== "ol") {
        flushList();
        html += "<ol>";
        list = "ol";
      }
      html += `<li>${inlineMarkdown(escapeHtml(line.replace(/^\s*\d+[.)]\s+/, "")))}</li>`;
      continue;
    }
    if (/^>\s?/.test(line)) {
      flushPara();
      flushList();
      html += `<blockquote>${inlineMarkdown(escapeHtml(line.replace(/^>\s?/, "")))}</blockquote>`;
      continue;
    }
    flushList();
    para.push(line.trim());
  }
  if (inCode) html += `<pre><code>${escapeHtml(codeLines.join("\n"))}</code></pre>`;
  flushPara();
  flushList();
  return html;
}

function timeLabel(epochSeconds) {
  const date = epochSeconds ? new Date(epochSeconds * 1000) : new Date();
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function relativeTime(epochSeconds) {
  if (!epochSeconds) return "";
  const diff = Date.now() / 1000 - epochSeconds;
  if (diff < 60) return "just now";
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  const date = new Date(epochSeconds * 1000);
  return date.toLocaleDateString([], { month: "short", day: "numeric" });
}

function toast(message, kind = "") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`.trim();
  el.textContent = message;
  ui.toasts.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

/* Sound effects: generated tones, deliberately sparing — relay finished,
   relay failed, and "keyboard needed". No per-stage sounds. */
let audioCtx = null;

function unlockAudio() {
  try {
    if (!audioCtx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) audioCtx = new AC();
    }
    if (audioCtx && audioCtx.state === "suspended") audioCtx.resume();
  } catch (_) {
    /* audio is best-effort */
  }
}
document.addEventListener("pointerdown", unlockAudio);
document.addEventListener("keydown", unlockAudio);

function _tone(freq, { type = "sine", at = 0, dur = 0.18, gain = 0.1 } = {}) {
  const t = audioCtx.currentTime + at;
  const osc = audioCtx.createOscillator();
  const amp = audioCtx.createGain();
  osc.type = type;
  osc.frequency.value = freq;
  amp.gain.setValueAtTime(0.0001, t);
  amp.gain.exponentialRampToValueAtTime(gain, t + 0.02);
  amp.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  osc.connect(amp).connect(audioCtx.destination);
  osc.start(t);
  osc.stop(t + dur + 0.05);
}

function playSound(kind) {
  if (!S.sounds) return;
  unlockAudio();
  if (!audioCtx) return;
  try {
    if (kind === "complete") {
      _tone(659.25, { at: 0, dur: 0.16 });
      _tone(880.0, { at: 0.12, dur: 0.3, gain: 0.11 });
    } else if (kind === "error") {
      _tone(196.0, { type: "triangle", at: 0, dur: 0.3, gain: 0.09 });
    } else if (kind === "alert") {
      _tone(987.77, { at: 0, dur: 0.09, gain: 0.08 });
      _tone(987.77, { at: 0.16, dur: 0.09, gain: 0.08 });
    }
  } catch (_) {
    /* audio is best-effort */
  }
}

function modeInfo(id) {
  if (id === "chat") return CHAT_MODE;
  return S.modes.find((m) => m.id === id) || S.modes[1] || S.modes[0];
}

function isChat() {
  return S.appMode === "chat";
}

function chatStatusLabel(status) {
  return CHAT_STATUS_LABELS[status] || status || "Unknown";
}

function participantLabel(id) {
  const meta = SENDERS[id];
  return meta ? meta.label : id;
}

function setEngine(state, text) {
  S.engine = state;
  ui.engine.dataset.state = state;
  ui.engine.querySelector("span").textContent =
    text ||
    {
      starting: "Starting engine…",
      ready: "Engine ready",
      busy: "Relay running…",
      error: "Engine unavailable",
    }[state] ||
    state;
}

async function call(cmd, payload) {
  try {
    return await window.relay.request(cmd, payload || {});
  } catch (error) {
    const raw = String(error && error.message ? error.message : error);
    throw new Error(raw.replace(/^Error invoking remote method '[^']+':\s*/, ""));
  }
}

function atBottom() {
  const el = ui.transcript;
  return el.scrollHeight - el.scrollTop - el.clientHeight < 150;
}

function scrollToBottom(force = false) {
  const el = ui.transcript;
  if (force || atBottom()) {
    el.scrollTop = el.scrollHeight;
  }
}

/* ------------------------------------------------------------- rendering */

function renderModeControls() {
  ui.modeSwitch.innerHTML = "";
  for (const mode of S.modes) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = mode.label;
    button.dataset.mode = mode.id;
    button.addEventListener("click", () => selectMode(mode.id));
    ui.modeSwitch.appendChild(button);
  }
  renderAppMode();
}

function renderRelayCards() {
  ui.modeCards.innerHTML = "";
  for (const mode of S.modes) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "mode-card";
    card.dataset.mode = mode.id;
    const flow = mode.stages.map((s) => s.label.replace("Gemini ", "")).join(" → ");
    card.innerHTML =
      `<strong>${escapeHtml(mode.label)}<small>${mode.stages.length} stages</small></strong>` +
      `<div class="flow">${escapeHtml(flow)}</div>`;
    card.addEventListener("click", () => {
      selectMode(mode.id);
      ui.prompt.focus();
    });
    ui.modeCards.appendChild(card);
  }
}

function renderAppMode() {
  const chat = isChat();
  for (const button of ui.appModeSwitch.children) {
    button.classList.toggle("selected", button.dataset.app === S.appMode);
  }
  ui.modeSwitch.hidden = chat;
  ui.chatBar.hidden = !chat;
  renderChatOptions();
  if (ui.emptyTitle) {
    ui.emptyTitle.textContent = chat
      ? "One prompt. A real discussion."
      : "Give one prompt. Get a defended answer.";
  }
  if (!S.conversationId) {
    ui.title.textContent = chat ? "New discussion" : "New relay";
  }
  if (ui.emptyCopy) {
    ui.emptyCopy.textContent = chat
      ? "Every selected model answers independently first, then reviews the others. Disagreement is allowed; agreement is reported only when the models say so."
      : "A first model drafts, the others critique, and the last stage owns the final answer. Every turn stays visible.";
  }
  if (chat) renderChatCards();
  else {
    renderRelayCards();
    refreshModeSelection();
  }
  renderChatConsensus();
  updateMeta();
}

function renderChatCards() {
  ui.modeCards.innerHTML = "";
  const selected = S.chatParticipants.map(participantLabel);
  const cards = [
    {
      title: "Independent round 1",
      flow: selected.length
        ? selected.join(" · ")
        : "Pick at least one model",
    },
    {
      title: "Cross-review",
      flow: "Rounds 2+ read every earlier turn",
    },
    {
      title: "Honest status",
      flow: "AGREE · DISAGREE · REVISE · NEEDS_INFO · COMPLETE",
    },
  ];
  for (const info of cards) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "mode-card";
    card.disabled = true;
    card.innerHTML =
      `<strong>${escapeHtml(info.title)}</strong>` +
      `<div class="flow">${escapeHtml(info.flow)}</div>`;
    ui.modeCards.appendChild(card);
  }
}

function renderChatOptions() {
  const options = S.chatOptions.length
    ? S.chatOptions
    : DEFAULT_CHAT_PARTICIPANTS.map((id) => ({ id, label: participantLabel(id) }));
  ui.chatParticipants.innerHTML = "";
  for (const option of options) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className =
      "participant-chip" + (S.chatParticipants.includes(option.id) ? " selected" : "");
    chip.dataset.sender = option.id;
    chip.innerHTML = `<span class="dot"></span>${escapeHtml(option.label)}`;
    chip.title = S.chatParticipants.includes(option.id)
      ? "Participating — click to remove"
      : "Not participating — click to add";
    chip.addEventListener("click", () => toggleChatParticipant(option.id));
    ui.chatParticipants.appendChild(chip);
  }
  ui.chatRounds.value = String(S.chatMaxRounds);
  ui.chatConsensus.checked = S.chatStopOnConsensus;
}

function toggleChatParticipant(id) {
  if (S.busy) {
    toast("A discussion is running. Stop it before changing participants.", "error");
    return;
  }
  const selected = new Set(S.chatParticipants);
  if (selected.has(id)) {
    if (selected.size <= 1) {
      toast("Keep at least one participant.", "error");
      return;
    }
    selected.delete(id);
  } else {
    selected.add(id);
  }
  S.chatParticipants = [...selected];
  S.settings.chat_participants = [...selected];
  renderChatOptions();
  renderAppMode();
  updateSetting("chat_participants", [...selected]);
}

async function selectAppMode(mode) {
  if (S.appMode === mode) return;
  if (S.busy) {
    toast("A run is in progress. Stop it before switching modes.", "error");
    return;
  }
  S.appMode = mode;
  S.settings.app_mode = mode;
  if (S.conversationId) resetView();
  renderAppMode();
  updateComposer();
  updateMeta();
  try {
    await call("settings", { patch: { app_mode: mode } });
  } catch (error) {
    toast(error.message, "error");
  }
}

function renderChatConsensus() {
  const pill = ui.consensusPill;
  if (!pill) return;
  if (!isChat()) {
    pill.hidden = true;
    return;
  }
  const statuses = Object.values(S.chatStatuses);
  if (!statuses.length && !S.busy && !S.conversationId) {
    pill.hidden = true;
    return;
  }
  const unresolved = statuses.filter((status) =>
    ["disagree", "revise", "needs_information"].includes(status)
  ).length;
  const failed = statuses.filter((status) => status === "failed").length;
  pill.hidden = false;
  pill.querySelector("span").textContent = S.chatConsensus
    ? "Consensus"
    : unresolved
      ? `${unresolved} open`
      : failed
        ? `${failed} failed`
        : S.busy
          ? "Discussing"
          : "No objections";
  pill.dataset.state = S.chatConsensus
    ? "agreed"
    : unresolved || failed
      ? "open"
      : "working";
}

function refreshModeSelection() {
  const current = S.settings.mode || "advanced";
  for (const button of ui.modeSwitch.children) {
    button.classList.toggle("selected", button.dataset.mode === current);
  }
  for (const card of ui.modeCards.children) {
    card.classList.toggle("selected", card.dataset.mode === current);
  }
  const mode = modeInfo(current);
  const flow = mode.stages
    .map((s) => (s.role === "final" ? `${s.label} (final)` : s.label))
    .join(" → ");
  ui.pipeline.textContent = `${mode.label}: ${flow}`;
}

async function selectMode(id) {
  if (S.settings.mode === id) return;
  if (S.busy) {
    toast("A relay is running. Stop it before changing the mode.", "error");
    return;
  }
  S.settings.mode = id;
  refreshModeSelection();
  updateMeta();
  try {
    await call("settings", { patch: { mode: id } });
  } catch (error) {
    toast(error.message, "error");
  }
}

function clearTranscript() {
  ui.transcript.innerHTML = "";
  ui.transcript.appendChild(ui.empty);
  ui.empty.hidden = false;
  S.cards.clear();
  S.renderedConversationId = null;
  S.stages = [];
  S.activeStage = null;
  S.chatRounds = 0;
  S.chatStatuses = {};
  S.chatConsensus = false;
  S.chatSummary = "";
  if (ui.consensusPill) ui.consensusPill.hidden = true;
  setProgress(0, false);
}

function showTranscript() {
  ui.empty.hidden = true;
}

function updateMeta() {
  if (isChat()) {
    const limit = S.chatRoundsLimit || S.chatMaxRounds || 3;
    if (S.busy) {
      ui.meta.textContent = `Chat · round ${Math.max(1, S.chatRounds)} of ${limit} · ${S.chatParticipants.length} model(s)`;
    } else if (S.conversationId) {
      ui.meta.textContent = `Chat · ${S.chatRounds || "?"} round(s) · ${S.chatParticipants.length} model(s) · status comes from each model`;
    } else {
      ui.meta.textContent = `Chat · ${S.chatParticipants.length} model(s) · independent round 1, cross-review after`;
    }
    ui.pipeline.textContent = `Participants: ${S.chatParticipants
      .map(participantLabel)
      .join(" · ")} — agreement only from STATUS lines`;
    return;
  }
  const mode = modeInfo(S.settings.mode || "advanced");
  if (S.busy && S.activeStage) {
    const index = S.stages.findIndex((s) => s.id === S.activeStage);
    const stage = S.stages[index];
    if (stage) {
      ui.meta.textContent = `${mode.label} · stage ${index + 1} of ${S.stages.length} — ${stage.label} is ${verbFor(stage.role)}`;
      return;
    }
  }
  if (S.busy) {
    ui.meta.textContent = `${mode.label} · preparing…`;
    return;
  }
  if (S.conversationId) {
    ui.meta.textContent = `${mode.label} · ${mode.stages.length} stages · final answer is the last stage`;
    return;
  }
  ui.meta.textContent = `${mode.label} · ${mode.stages.length} stages · pick a mode and send a prompt.`;
}

function verbFor(role) {
  return (
    {
      draft: "drafting",
      critique: "critiquing",
      review: "reviewing",
      final: "writing the final answer",
    }[role] || "working"
  );
}

function setProgress(fraction, active) {
  ui.progress.dataset.active = active ? "true" : "false";
  ui.progressFill.style.width = `${Math.max(0, Math.min(1, fraction)) * 100}%`;
}

function makeCard({ messageId, sender, role, title, content, status, seconds, createdAt, primary, error, chatStatus, roundNo }) {
  const meta = SENDERS[sender] || { label: sender, short: "?" };
  const el = document.createElement("article");
  el.className = "msg" + (primary ? " primary" : "");
  el.dataset.sender = sender;
  el.dataset.role = role || "";
  el.dataset.status = status || "running";
  if (messageId != null) el.dataset.messageId = String(messageId);

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = meta.short;
  avatar.title = meta.label;

  const card = document.createElement("div");
  card.className = "msg-card";

  const head = document.createElement("div");
  head.className = "msg-head";

  const senderEl = document.createElement("span");
  senderEl.className = "sender";
  senderEl.textContent = meta.label;
  head.appendChild(senderEl);

  if (role && role !== "prompt" && role !== "plan") {
    const chip = document.createElement("span");
    chip.className = "role-chip";
    chip.textContent = role;
    head.appendChild(chip);
  }
  if (roundNo) {
    const round = document.createElement("span");
    round.className = "round-chip";
    round.textContent = `round ${roundNo}`;
    head.appendChild(round);
  }
  if (chatStatus) {
    const statusChip = document.createElement("span");
    statusChip.className = "chat-status";
    statusChip.dataset.status = chatStatus;
    statusChip.textContent = chatStatusLabel(chatStatus);
    head.appendChild(statusChip);
  }
  if (primary) {
    const chip = document.createElement("span");
    chip.className = "primary-chip";
    chip.textContent = "primary source";
    head.appendChild(chip);
  }

  const time = document.createElement("span");
  time.className = "msg-time";
  time.textContent = timeLabel(createdAt);
  head.appendChild(time);

  const secondsEl = document.createElement("span");
  secondsEl.className = "msg-seconds";
  secondsEl.textContent = seconds != null ? `${Number(seconds).toFixed(1)}s` : "";
  head.appendChild(secondsEl);

  const body = document.createElement("div");
  body.className = "msg-body";

  const foot = document.createElement("div");
  foot.className = "msg-foot";
  const footStatus = document.createElement("span");
  foot.appendChild(footStatus);

  const errorEl = document.createElement("div");
  errorEl.className = "msg-error";
  errorEl.hidden = true;

  card.appendChild(head);
  card.appendChild(body);
  card.appendChild(foot);
  card.appendChild(errorEl);
  el.appendChild(avatar);
  el.appendChild(card);

  if (content) {
    body.innerHTML = renderMarkdown(content);
  }
  if (status === "running") {
    if (!content) showThinking(body);
    footStatus.innerHTML = '<span class="stream-dot"></span> streaming';
  } else if (status === "error") {
    footStatus.textContent = "failed";
    if (error) {
      errorEl.hidden = false;
      errorEl.textContent = error;
    }
  } else if (status === "stopped") {
    footStatus.textContent = "stopped";
  } else {
    footStatus.textContent = "";
  }
  if (title) el.title = title;

  if (messageId != null) S.cards.set(messageId, el);
  return el;
}

function showThinking(body) {
  body.innerHTML =
    '<span class="thinking"><i></i><i></i><i></i>&nbsp;waiting for the first tokens</span>';
}

function setCardText(el, text) {
  const body = el.querySelector(".msg-body");
  if (!body) return;
  if (!text) {
    if (!body.querySelector(".thinking")) showThinking(body);
    return;
  }
  body.innerHTML = renderMarkdown(text);
}

function setCardStatus(el, status, seconds, error) {
  el.dataset.status = status;
  if (seconds != null) {
    const sec = el.querySelector(".msg-seconds");
    if (sec) sec.textContent = `${Number(seconds).toFixed(1)}s`;
  }
  const foot = el.querySelector(".msg-foot");
  if (foot) {
    foot.innerHTML = "";
    const chip = document.createElement("span");
    if (status === "running") {
      chip.innerHTML = '<span class="stream-dot"></span> streaming';
    } else if (status === "error") {
      chip.textContent = "failed";
    } else if (status === "stopped") {
      chip.textContent = "stopped";
    }
    foot.appendChild(chip);
  }
  const errorEl = el.querySelector(".msg-error");
  if (errorEl) {
    errorEl.hidden = !error;
    if (error) errorEl.textContent = error;
  }
}

function appendMessage(el) {
  showTranscript();
  ui.transcript.appendChild(el);
}

function setCardChatStatus(el, status) {
  if (!el || !status) return;
  const head = el.querySelector(".msg-head");
  if (!head) return;
  let chip = head.querySelector(".chat-status");
  if (!chip) {
    chip = document.createElement("span");
    chip.className = "chat-status";
    const time = head.querySelector(".msg-time");
    if (time) head.insertBefore(chip, time);
    else head.appendChild(chip);
  }
  chip.dataset.status = status;
  chip.textContent = chatStatusLabel(status);
}

function addRoundDivider(roundNo, label) {
  const el = document.createElement("div");
  el.className = "round-divider";
  if (roundNo) el.dataset.round = String(roundNo);
  el.innerHTML = `<span>${escapeHtml(label || `Round ${roundNo}`)}</span>`;
  appendMessage(el);
  return el;
}

/* ---------------------------------------------------------------- history */

async function loadHistory() {
  try {
    const data = await call("history");
    S.history = data.conversations || [];
    renderHistory();
  } catch (error) {
    /* engine may still be starting; boot retries */
  }
}

function renderHistory() {
  ui.history.innerHTML = "";
  if (!S.history.length) {
    const empty = document.createElement("div");
    empty.className = "history-empty";
    empty.textContent = "No relays yet.";
    ui.history.appendChild(empty);
    return;
  }
  for (const conversation of S.history) {
    const item = document.createElement("div");
    item.className = "history-item";
    item.dataset.id = conversation.id;
    if (conversation.id === S.conversationId) item.classList.add("active");

    const title = document.createElement("button");
    title.type = "button";
    title.className = "history-title";
    title.textContent = conversation.title || "Untitled relay";
    title.title = conversation.title || "";
    title.addEventListener("click", () => openConversation(conversation.id));

    const meta = document.createElement("div");
    meta.className = "history-meta";
    const dot = document.createElement("span");
    dot.className = "status-dot " + (conversation.error ? "error" : "done");
    const mode = document.createElement("span");
    mode.className = "history-mode";
    mode.textContent = modeInfo(conversation.mode || "advanced").label;
    const when = document.createElement("span");
    when.textContent = relativeTime(conversation.updated);
    meta.append(dot, mode, when);

    const del = document.createElement("button");
    del.type = "button";
    del.className = "history-delete";
    del.title = "Delete this relay";
    del.textContent = "✕";
    del.addEventListener("click", async (event) => {
      event.stopPropagation();
      if (S.busy) {
        toast("A relay is running. Stop it before deleting conversations.", "error");
        return;
      }
      if (!confirm(`Delete “${conversation.title}”? This cannot be undone.`)) return;
      try {
        await call("delete", { conversation_id: conversation.id });
        if (S.conversationId === conversation.id && !S.busy) resetView();
        await loadHistory();
      } catch (error) {
        toast(error.message, "error");
      }
    });

    item.append(title, meta, del);
    ui.history.appendChild(item);
  }
}

async function openConversation(id) {
  if (S.busy) {
    toast("A relay is running. Stop it before opening another conversation.", "error");
    return;
  }
  try {
    const data = await call("conversation", { conversation_id: id });
    const chatConversation = data.mode === "chat";
    S.appMode = chatConversation ? "chat" : "relay";
    S.settings.app_mode = S.appMode;
    if (!chatConversation) S.settings.mode = data.mode || S.settings.mode;
    S.conversationId = data.id;
    S.conversationTitle = data.title;
    S.attachedConversation = id;
    S.renderedConversationId = id;
    S.stages = (data.messages || [])
      .filter((m) => m.stage_id)
      .map((m) => ({ id: m.stage_id, sender: m.sender }));
    S.activeStage = null;
    S.cards.clear();
    S.chatRounds = 0;
    S.chatStatuses = {};
    S.chatConsensus = false;
    S.chatSummary = "";
    S.chatRoundsLimit = S.chatMaxRounds;
    ui.transcript.innerHTML = "";
    showTranscript();
    ui.title.textContent = data.title || (chatConversation ? "Discussion" : "Relay");
    if (data.error) showError(data.error);
    else hideError();
    if (!chatConversation) refreshModeSelection();
    setProgress(0, false);

    if (chatConversation) {
      const senders = [];
      const latest = {};
      let maxRound = 0;
      for (const message of data.messages || []) {
        if (message.sender !== "user" && message.sender !== "orchestrator") {
          if (!senders.includes(message.sender)) senders.push(message.sender);
        }
        if (message.round) maxRound = Math.max(maxRound, message.round);
        if (message.role === "chat" && message.chat_status) {
          latest[message.sender] = message.chat_status;
        }
      }
      if (senders.length) {
        S.chatParticipants = senders.filter((sender) => SENDERS[sender]);
      }
      S.chatRounds = maxRound;
      S.chatStatuses = latest;
      const statuses = Object.values(latest);
      S.chatConsensus =
        maxRound >= 2 &&
        statuses.length >= 2 &&
        statuses.every((status) => status === "agree" || status === "complete");
    }

    // The badge belongs to the message that actually holds the conversation's
    // stored final answer — even if a later follow-up run failed. Chat
    // conversations have a summary instead of a single authority.
    const finalText = (data.final_text || "").trim();
    const primaryId =
      !chatConversation && finalText
        ? (
            [...(data.messages || [])]
              .reverse()
              .find(
                (m) =>
                  m.stage_id &&
                  m.status === "done" &&
                  (m.content || "").trim() === finalText
              ) || {}
          ).id
        : null;

    let lastRound = 0;
    for (const message of data.messages || []) {
      if (chatConversation && message.round && message.round !== lastRound) {
        addRoundDivider(message.round);
        lastRound = message.round;
      }
      const primary = primaryId != null && message.id === primaryId;
      const el = makeCard({
        messageId: message.stage_id ? null : message.id,
        sender: message.sender,
        role: message.role,
        title: message.stage_id,
        content: message.content,
        status: message.status,
        seconds: message.seconds,
        createdAt: message.created,
        primary: Boolean(primary),
        chatStatus: message.chat_status,
        roundNo: chatConversation ? message.round : null,
      });
      ui.transcript.appendChild(el);
    }
    renderAppMode();
    renderChatConsensus();
    updateMeta();
    scrollToBottom(true);
    renderHistory();
    if (data.error) showError(data.error);
  } catch (error) {
    toast(error.message, "error");
  }
}

function resetView() {
  S.conversationId = null;
  S.renderedConversationId = null;
  S.conversationTitle = null;
  S.activeStage = null;
  S.stages = [];
  clearTranscript();
  hideError();
  ui.title.textContent = isChat() ? "New discussion" : "New relay";
  updateMeta();
  renderAppMode();
  renderHistory();
  ui.prompt.focus();
}

/* --------------------------------------------------------------- settings */

function applyState(state) {
  if (!state) return;
  S.busy = Boolean(state.busy);
  S.settings = { ...S.settings, ...(state.settings || {}) };
  S.mapping = state.mode_mapping || {};
  if (Array.isArray(state.modes) && state.modes.length) S.modes = state.modes;
  S.notifications = S.settings.notifications !== false;
  S.minimizeToTray = S.settings.minimize_to_tray !== false;
  S.sounds = S.settings.sounds !== false;
  S.backgroundMode = Boolean(S.settings.background_mode);
  S.appMode = state.app_mode || S.settings.app_mode || S.appMode || "relay";
  if (Array.isArray(state.chat_participants) && state.chat_participants.length) {
    S.chatOptions = state.chat_participants;
  }
  const selected = Array.isArray(S.settings.chat_participants)
    ? S.settings.chat_participants.filter((id) => SENDERS[id])
    : [];
  if (selected.length) S.chatParticipants = [...new Set(selected)];
  S.chatMaxRounds = Math.max(
    1,
    Math.min(6, Number(S.settings.chat_max_rounds) || 3)
  );
  S.chatMaxSeconds = Math.max(
    30,
    Math.min(7200, Number(S.settings.chat_max_seconds) || 600)
  );
  S.chatStopOnConsensus = S.settings.chat_stop_on_consensus !== false;
  S.chatRoundsLimit = S.chatMaxRounds;
  renderModeControls();
  applySettingsToInputs();
  renderMapping();
  updateComposer();
  updateMeta();
  setEngine(S.busy ? "busy" : "ready", S.busy ? "Relay running…" : "Engine ready");
  window.relay.appAction("set-notifications", S.notifications);
  window.relay.appAction("set-minimize-to-tray", S.minimizeToTray);
}

function applySettingsToInputs() {
  ui.reuse.checked = S.settings.reuse_chat !== false;
  $("set-reuse").checked = S.settings.reuse_chat !== false;
  $("set-notifications").checked = S.settings.notifications !== false;
  $("set-tray").checked = S.settings.minimize_to_tray !== false;
  $("set-login").checked = Boolean(S.settings.launch_at_login);
  $("set-background").checked = Boolean(S.settings.background_mode);
  $("set-sounds").checked = S.settings.sounds !== false;
  $("set-chat-rounds").value = String(S.chatMaxRounds);
  $("set-chat-seconds").value = String(S.chatMaxSeconds);
  $("set-chat-consensus").checked = S.chatStopOnConsensus;
}

function renderMapping() {
  for (const slot of ["hydrogen", "neon"]) {
    const select = $(`mode-${slot}`);
    const current = S.mapping[slot] || "";
    select.innerHTML = "";
    const blank = document.createElement("option");
    blank.value = "";
    blank.textContent = "Not assigned";
    select.appendChild(blank);

    const labels = new Set(S.discovered.map((o) => o.label));
    if (current) labels.add(current);
    for (const label of labels) {
      const option = document.createElement("option");
      option.value = label;
      option.textContent = label;
      select.appendChild(option);
    }
    select.value = current;
  }
}

async function saveMapping(slot, label) {
  try {
    const data = await call("set_mode", { slot, label: label || null });
    S.mapping = data.mode_mapping || {};
    renderMapping();
    toast(label ? `Assigned ${label}` : "Assignment cleared", "ok");
  } catch (error) {
    renderMapping();
    toast(error.message, "error");
  }
}

async function discoverModes() {
  const promptText = S.backgroundMode
    ? "Discovering modes reads the Gemini picker in the hidden background " +
      "Chrome. Nothing will take focus.\n\nContinue?"
    : "Discovering modes brings Chrome to the front and drives the mode menu " +
      "with real key presses. Do not touch the keyboard until it finishes.\n\n" +
      "Continue?";
  if (!confirm(promptText)) {
    return;
  }
  const button = $("discover-modes");
  button.disabled = true;
  button.textContent = "Reading picker…";
  try {
    const data = await call("discover_modes");
    S.discovered = data.options || [];
    renderMapping();
    if (!S.discovered.length) {
      toast("No modes were found in the Gemini picker.", "error");
    } else {
      toast(`Found ${S.discovered.length} mode(s). Assign Hydrogen and Neon.`, "ok");
    }
  } catch (error) {
    toast(error.message, "error");
  } finally {
    button.disabled = S.busy;
    button.textContent = "Discover modes";
  }
}

async function checkModels() {
  const button = $("check-models");
  button.disabled = true;
  button.textContent = "Checking…";
  ui.health.innerHTML = "";
  try {
    const data = await call("health");
    for (const row of data.providers || []) {
      const el = document.createElement("div");
      el.className = "health-row";
      const name = document.createElement("b");
      name.textContent = row.label || row.provider || "model";
      const status = document.createElement("span");
      if (row.error) {
        status.className = "bad";
        status.textContent = row.error;
      } else {
        const ok = row.signed_in && row.composer === "ok";
        status.className = ok ? "ok" : "bad";
        status.textContent = row.signed_in
          ? `signed in · ${row.composer === "ok" ? "ready" : "composer missing"}${row.mode ? ` · ${row.mode}` : ""}`
          : "signed out";
      }
      el.append(name, status);
      ui.health.appendChild(el);
    }
  } catch (error) {
    toast(error.message, "error");
  } finally {
    button.disabled = S.busy;
    button.textContent = "Check models";
  }
}

/* ------------------------------------------------------------------ relay */

function composePrompt(text, files) {
  if (!files.length) return text;
  // Gemini stages type with real keystrokes, so keep the total attachment
  // text small enough to send in a reasonable time and to fit context.
  const LIMIT = 40000;
  let used = 0;
  const blocks = files.map((file) => {
    const body = String(file.content || "");
    const room = LIMIT - used;
    if (room <= 0) {
      return `### ${file.name}\n[omitted: attachments already total ${LIMIT} characters]`;
    }
    const piece = body.slice(0, Math.min(60000, room));
    used += piece.length;
    const cut = piece.length < body.length ? "\n[truncated]" : "";
    return `### ${file.name}\n\`\`\`\n${piece}${cut}\n\`\`\``;
  });
  return `${text}\n\n---\nAttached files:\n${blocks.join("\n\n")}`;
}

async function sendPrompt() {
  if (isChat()) {
    await sendChat();
    return;
  }
  if (S.busy) {
    toast("A relay is already running. Stop it first.", "error");
    return;
  }
  const text = ui.prompt.value.trim();
  if (!text && !S.attachments.length) {
    ui.prompt.focus();
    return;
  }
  const payload = {
    prompt: composePrompt(text, S.attachments),
    mode: S.settings.mode || "advanced",
  };
  if (S.conversationId) payload.conversation_id = S.conversationId;
  if (S.settings.reuse_chat === false) payload.new_chat = true;

  S.busy = true;
  updateComposer();
  setEngine("busy", "Relay running…");
  hideError();

  try {
    await call("run", payload);
    ui.prompt.value = "";
    S.attachments = [];
    renderAttachments();
    autoGrow();
  } catch (error) {
    S.busy = false;
    updateComposer();
    setEngine("ready");
    toast(error.message, "error");
  }
}

async function stopRelay() {
  try {
    await call(isChat() ? "chat_stop" : "stop");
    ui.stop.disabled = true;
    ui.stop.querySelector("span").textContent = "Stopping…";
    toast(
      isChat()
        ? "Stopping after the current model finishes its turn."
        : "Stopping after the current stage. Gemini turns finish their reply first."
    );
  } catch (error) {
    toast(error.message, "error");
  }
}

async function sendChat() {
  if (S.busy) {
    toast("A discussion is already running. Stop it first.", "error");
    return;
  }
  const text = ui.prompt.value.trim();
  if (!text && !S.attachments.length) {
    ui.prompt.focus();
    return;
  }
  if (S.chatParticipants.length < 2) {
    toast("Choose at least two models for a discussion.", "error");
    return;
  }
  const payload = {
    prompt: composePrompt(text, S.attachments),
    participants: [...S.chatParticipants],
    max_rounds: S.chatMaxRounds,
    max_seconds: S.chatMaxSeconds,
    stop_on_consensus: S.chatStopOnConsensus,
  };
  if (S.conversationId) payload.conversation_id = S.conversationId;
  if (S.settings.reuse_chat === false) payload.new_chat = true;

  S.busy = true;
  S.chatRounds = 0;
  S.chatRoundsLimit = S.chatMaxRounds;
  S.chatStatuses = {};
  S.chatConsensus = false;
  S.chatSummary = "";
  updateComposer();
  setEngine("busy", "Discussion running…");
  renderChatConsensus();
  hideError();

  try {
    await call("chat_run", payload);
    ui.prompt.value = "";
    S.attachments = [];
    renderAttachments();
    autoGrow();
  } catch (error) {
    S.busy = false;
    updateComposer();
    setEngine("ready");
    toast(error.message, "error");
  }
}

function updateComposer() {
  ui.send.disabled = S.busy;
  ui.stop.hidden = !S.busy;
  ui.stop.disabled = false;
  ui.stop.querySelector("span").textContent = "Stop";
  ui.prompt.placeholder = S.busy
    ? "Run in progress — you can draft the next prompt…"
    : isChat()
      ? "Ask the models… (Enter to send, Shift+Enter for a new line)"
      : "Ask the relay… (Enter to send, Shift+Enter for a new line)";
  updateSettingsControls();
}

function updateSettingsControls() {
  // Changing tabs, discovering modes, remapping slots or flipping background
  // mode mid-run would make the rest of the pipeline act on a different model
  // (or browser) than the cards promise.
  for (const id of [
    "mode-hydrogen",
    "mode-neon",
    "discover-modes",
    "open-sites",
    "check-models",
    "set-background",
    "chat-rounds",
    "chat-consensus-toggle",
    "set-chat-rounds",
    "set-chat-seconds",
    "set-chat-consensus",
  ]) {
    const el = $(id);
    if (el) el.disabled = S.busy;
  }
  for (const chip of ui.chatParticipants.querySelectorAll(".participant-chip")) {
    chip.disabled = S.busy;
  }
}

/* ---------------------------------------------------------- relay events */

function handleEvent(event, data) {
  switch (event) {
    case "ready": {
      setEngine("ready", "Engine ready");
      break;
    }
    case "state": {
      applyState(data);
      break;
    }
    case "provider_status": {
      if (data.status === "starting") setEngine("starting", "Launching Chrome…");
      else if (data.status === "ready") setEngine(S.busy ? "busy" : "ready");
      else if (data.status === "error") {
        setEngine("error", "Chrome failed");
        toast(data.error || "Chrome could not start.", "error");
      }
      break;
    }
    case "run_started":
      onRunStarted(data);
      break;
    case "stage_started":
      onStageStarted(data);
      break;
    case "stage_progress":
      onStageProgress(data);
      break;
    case "stage_finished":
      onStageFinished(data);
      break;
    case "stage_failed":
      onStageFailed(data);
      break;
    case "run_finished":
      onRunFinished(data);
      break;
    case "chat_started":
      onChatStarted(data);
      break;
    case "chat_round_started":
      onChatRoundStarted(data);
      break;
    case "chat_turn_started":
      onChatTurnStarted(data);
      break;
    case "chat_turn_progress":
      onChatTurnProgress(data);
      break;
    case "chat_turn_finished":
      onChatTurnFinished(data);
      break;
    case "chat_turn_failed":
      onChatTurnFailed(data);
      break;
    case "chat_status":
      onChatStatus(data);
      break;
    case "chat_circular":
      toast("The discussion became circular — stopping early.", "error");
      break;
    case "chat_finished":
      onChatFinished(data);
      break;
    case "focus_required":
      playSound("alert");
      showFocus(data);
      break;
    case "mode_changed": {
      toast(`Gemini mode: ${data.mode}`, "ok");
      break;
    }
    case "mode_mapping": {
      S.mapping = data || {};
      renderMapping();
      break;
    }
    case "sidecar_exit": {
      const wasBusy = S.busy;
      setEngine("error", "Engine stopped");
      S.busy = false;
      S.activeStage = null;
      S.chatConsensus = false;
      hideFocus();
      updateComposer();
      updateMeta();
      renderChatConsensus();
      setProgress(0, false);
      if (wasBusy) {
        playSound("error");
        showError(
          "The relay engine stopped. The run was interrupted — open Settings → " +
            "Restart engine to bring it back."
        );
      }
      loadHistory();
      break;
    }
    default:
      break;
  }
}

function onRunStarted(data) {
  S.busy = true;
  S.appMode = "relay";
  S.settings.app_mode = "relay";
  S.chatConsensus = false;
  if (ui.consensusPill) ui.consensusPill.hidden = true;
  S.conversationId = data.conversation_id;
  S.stages = (data.stages || []).map((stage) => ({ ...stage, status: "pending" }));
  S.activeStage = null;
  S.cards.clear();
  S.settings.mode = data.mode || S.settings.mode;
  S.conversationTitle =
    (data.prompt || "").split("\n")[0].slice(0, 80) || "Relay";
  ui.title.textContent = S.conversationTitle;

  if (S.renderedConversationId !== data.conversation_id) {
    ui.transcript.innerHTML = "";
    showTranscript();
    S.renderedConversationId = data.conversation_id;
  }

  refreshModeSelection();
  renderAppMode();
  hideFocus();
  hideError();
  setProgress(0, true);
  updateComposer();
  updateMeta();
  setEngine("busy", "Relay running…");

  appendMessage(
    makeCard({
      messageId: null,
      sender: "user",
      role: "prompt",
      content: data.prompt,
      status: "done",
    })
  );
  appendMessage(
    makeCard({
      messageId: null,
      sender: "orchestrator",
      role: "plan",
      content: `${data.mode_label}: ${(data.stages || [])
        .map((s) => s.label)
        .join(" → ")}`,
      status: "done",
    })
  );
  scrollToBottom(true);
}

function onStageStarted(data) {
  const index = S.stages.findIndex((s) => s.id === data.stage_id);
  if (index >= 0) {
    S.stages[index].status = "running";
    S.stages[index].messageId = data.message_id;
    S.stages[index].label = data.label;
    S.stages[index].title = data.title;
  }
  S.activeStage = data.stage_id;
  if (data.sender !== "gemini_hydrogen" && data.sender !== "gemini_neon") {
    hideFocus();
  }
  setProgress(index >= 0 ? index / S.stages.length : 0, true);
  updateMeta();

  const el = makeCard({
    messageId: data.message_id,
    sender: data.sender,
    role: data.role || (index >= 0 ? S.stages[index].role : ""),
    title: data.title,
    content: "",
    status: "running",
  });
  appendMessage(el);
  scrollToBottom();
}

function onStageProgress(data) {
  const el = S.cards.get(data.message_id);
  if (!el) return;
  setCardText(el, data.text);
  scrollToBottom();
}

function clearPrimary() {
  // Only one message in a transcript is the authority: the newest final answer.
  // A follow-up run must take the badge away from the earlier final answer,
  // including cards rendered from history that are not tracked in S.cards.
  for (const card of ui.transcript.querySelectorAll(".msg.primary")) {
    card.classList.remove("primary");
    card.removeAttribute("title");
    const chip = card.querySelector(".primary-chip");
    if (chip) chip.remove();
  }
}

function onStageFinished(data) {
  const el = S.cards.get(data.message_id);
  const index = S.stages.findIndex((s) => s.id === data.stage_id);
  if (index >= 0) S.stages[index].status = "done";
  if (el) {
    setCardText(el, data.text);
    setCardStatus(el, "done", data.seconds);
    if (index === S.stages.length - 1) {
      clearPrimary();
      el.classList.add("primary");
      const head = el.querySelector(".msg-head");
      if (head && !head.querySelector(".primary-chip")) {
        const chip = document.createElement("span");
        chip.className = "primary-chip";
        chip.textContent = "primary source";
        head.insertBefore(chip, head.querySelector(".msg-time"));
      }
      el.title = "Primary source — the app's final answer";
    }
  }
  hideFocus();
  setProgress(index >= 0 ? (index + 1) / S.stages.length : 0, true);
  updateMeta();
  scrollToBottom();
}

function onStageFailed(data) {
  const el = S.cards.get(data.message_id);
  if (el) setCardStatus(el, "error", null, data.error);
  hideFocus();
}

function onRunFinished(data) {
  S.busy = false;
  S.activeStage = null;
  hideFocus();
  updateComposer();
  updateMeta();
  setEngine("ready", "Engine ready");

  const ok = data.status === "done";
  if (data.status === "done") playSound("complete");
  else if (data.status === "error") playSound("error");
  setProgress(ok ? 1 : 0.999, false);
  setTimeout(() => {
    if (!S.busy) setProgress(0, false);
  }, 1400);

  if (!ok) {
    showError(
      data.error === "stopped"
        ? "Stopped before the final stage finished."
        : data.error || "The relay did not finish."
    );
  }

  // A focus failure is actionable: let the user bring Chrome forward once the
  // run has stopped and retry.
  ui.focusButton.hidden = !(
    data.error && /focus|foreground|chrome window/i.test(data.error)
  );

  if (data.status === "done" && data.final_text) {
    ui.transcript.dataset.finalSender = data.final_sender || "";
  }

  loadHistory();
  if (S.conversationId) {
    S.renderedConversationId = S.conversationId;
  }
}

/* ------------------------------------------------------------ chat events */

function onChatStarted(data) {
  S.busy = true;
  S.appMode = "chat";
  S.settings.app_mode = "chat";
  S.conversationId = data.conversation_id;
  S.chatRounds = 0;
  S.chatRoundsLimit = data.max_rounds || S.chatMaxRounds;
  S.chatStatuses = {};
  S.chatConsensus = false;
  S.chatSummary = "";
  S.activeStage = null;
  S.cards.clear();
  S.conversationTitle =
    (data.prompt || "").split("\n")[0].slice(0, 80) || "Discussion";
  ui.title.textContent = S.conversationTitle;

  if (S.renderedConversationId !== data.conversation_id) {
    ui.transcript.innerHTML = "";
    showTranscript();
    S.renderedConversationId = data.conversation_id;
  } else if (ui.transcript.querySelector(".msg")) {
    // A follow-up message is a new discussion cycle in the same conversation.
    addRoundDivider(null, "New cycle");
  }

  renderAppMode();
  hideFocus();
  hideError();
  setProgress(0, true);
  updateComposer();
  updateMeta();
  setEngine("busy", "Discussion running…");

  appendMessage(
    makeCard({
      messageId: null,
      sender: "user",
      role: "prompt",
      content: data.prompt,
      status: "done",
    })
  );
  appendMessage(
    makeCard({
      messageId: null,
      sender: "orchestrator",
      role: "plan",
      content:
        `Chat · ${(data.participants || [])
          .map((p) => p.label)
          .join(" · ")} · up to ${data.max_rounds} round(s) · ` +
        (data.stop_on_consensus ? "stops on agreement" : "open-ended"),
      status: "done",
    })
  );
  scrollToBottom(true);
}

function onChatRoundStarted(data) {
  S.chatRounds = data.round;
  if (data.max_rounds) S.chatRoundsLimit = data.max_rounds;
  addRoundDivider(data.round);
  setProgress(
    S.chatRoundsLimit ? (data.round - 1) / S.chatRoundsLimit : 0,
    true
  );
  updateMeta();
  scrollToBottom();
}

function onChatTurnStarted(data) {
  const el = makeCard({
    messageId: data.message_id,
    sender: data.sender,
    role: "chat",
    title: `Round ${data.round}`,
    content: "",
    status: "running",
    roundNo: data.round,
  });
  appendMessage(el);
  scrollToBottom();
}

function onChatTurnProgress(data) {
  const el = S.cards.get(data.message_id);
  if (!el) return;
  setCardText(el, data.text);
  scrollToBottom();
}

function onChatTurnFinished(data) {
  const el = S.cards.get(data.message_id);
  if (el) {
    setCardText(el, data.text);
    setCardStatus(el, "done", data.seconds);
    setCardChatStatus(el, data.status);
  }
  S.chatStatuses[data.sender] = data.status;
  renderChatConsensus();
  updateMeta();
  scrollToBottom();
}

function onChatTurnFailed(data) {
  const el = S.cards.get(data.message_id);
  if (el) {
    setCardStatus(el, "error", null, data.error);
    setCardChatStatus(el, "failed");
  }
  S.chatStatuses[data.sender] = "failed";
  renderChatConsensus();
}

function onChatStatus(data) {
  S.chatStatuses = { ...(data.statuses || {}) };
  for (const sender of data.failed || []) S.chatStatuses[sender] = "failed";
  S.chatConsensus = Boolean(data.consensus);
  renderChatConsensus();
  updateMeta();
}

function onChatFinished(data) {
  S.busy = false;
  S.activeStage = null;
  hideFocus();
  updateComposer();
  setEngine("ready", "Engine ready");

  if (data.conversation_id) S.conversationId = data.conversation_id;
  S.chatConsensus = Boolean(data.consensus);
  S.chatRounds = data.rounds || S.chatRounds;
  if (Array.isArray(data.participants)) {
    for (const participant of data.participants) {
      S.chatStatuses[participant.sender] =
        participant.status || S.chatStatuses[participant.sender];
    }
  }
  for (const sender of data.failed || []) S.chatStatuses[sender] = "failed";

  if (data.summary) {
    S.chatSummary = data.summary;
    const summaryId = data.summary_message_id;
    const already = summaryId != null && S.cards.has(summaryId);
    if (!already) {
      appendMessage(
        makeCard({
          messageId: summaryId != null ? summaryId : null,
          sender: "orchestrator",
          role: "summary",
          content: data.summary,
          status: "done",
        })
      );
    }
  }

  const clean = data.status === "done";
  if (clean) playSound("complete");
  else if (data.status === "error") playSound("error");
  setProgress(clean ? 1 : 0.999, false);
  setTimeout(() => {
    if (!S.busy) setProgress(0, false);
  }, 1400);

  if (!clean) {
    if (data.stop_reason === "timeout") {
      showError("The discussion reached its time limit before everyone agreed.");
    } else if (data.status === "stopped") {
      showError("Stopped before the discussion finished.");
    } else {
      showError(data.error || "The discussion did not finish.");
    }
  }

  ui.focusButton.hidden = !(
    data.error && /focus|foreground|chrome window/i.test(data.error)
  );

  renderChatConsensus();
  updateMeta();
  loadHistory();
  if (S.conversationId) S.renderedConversationId = S.conversationId;
  scrollToBottom();
}

function showFocus(data) {
  S.lastFocus = data;
  ui.focusTitle.textContent = `${data.label} is typing in Chrome`;
  ui.focusText.textContent =
    data.message ||
    "Real keystrokes are being sent to Chrome. Do not switch windows until this stage finishes.";
  ui.focusBanner.hidden = false;
  // "Show Chrome" would have to change tabs, which is unsafe mid-run; offer it
  // after a focus failure instead (see onRunFinished).
  ui.focusButton.hidden = true;
}

function hideFocus() {
  ui.focusBanner.hidden = true;
  ui.focusButton.hidden = true;
}

function showError(message) {
  ui.errorText.textContent = message;
  ui.errorBanner.hidden = false;
}

function hideError() {
  ui.errorBanner.hidden = true;
}

/* ------------------------------------------------------------ attachments */

function renderAttachments() {
  ui.attachments.innerHTML = "";
  ui.attachments.hidden = S.attachments.length === 0;
  S.attachments.forEach((file, index) => {
    const chip = document.createElement("span");
    chip.className = "attachment" + (file.error ? " error" : "");
    chip.title = file.error || file.name;
    const name = document.createElement("span");
    name.textContent = file.error ? `${file.name} — ${file.error}` : file.name;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "✕";
    remove.addEventListener("click", () => {
      S.attachments.splice(index, 1);
      renderAttachments();
    });
    chip.append(name, remove);
    ui.attachments.appendChild(chip);
  });
}

async function pickFiles() {
  try {
    const data = await window.relay.pickFiles();
    for (const file of data.files || []) {
      if (file.error) {
        toast(`${file.name}: ${file.error}`, "error");
        continue;
      }
      S.attachments.push({ name: file.name, content: file.content });
    }
    renderAttachments();
    const total = S.attachments.reduce(
      (sum, file) => sum + String(file.content || "").length,
      0
    );
    if (total > 40000) {
      toast(
        "Attachments are long: only the first 40,000 characters are sent."
      );
    }
  } catch (error) {
    toast(error.message, "error");
  }
}

/* ------------------------------------------------------------------- boot */

function autoGrow() {
  ui.prompt.style.height = "auto";
  ui.prompt.style.height = `${Math.min(190, ui.prompt.scrollHeight)}px`;
}

function wire() {
  ui.send.addEventListener("click", sendPrompt);
  ui.stop.addEventListener("click", stopRelay);
  ui.attach.addEventListener("click", pickFiles);
  for (const button of ui.appModeSwitch.children) {
    button.addEventListener("click", () => selectAppMode(button.dataset.app));
  }
  ui.chatRounds.addEventListener("change", () => {
    const value = Math.max(1, Math.min(6, Number(ui.chatRounds.value) || 3));
    S.chatMaxRounds = value;
    S.chatRoundsLimit = value;
    updateSetting("chat_max_rounds", value);
    renderAppMode();
  });
  ui.chatConsensus.addEventListener("change", () => {
    S.chatStopOnConsensus = ui.chatConsensus.checked;
    updateSetting("chat_stop_on_consensus", ui.chatConsensus.checked);
    renderAppMode();
  });
  $("new-relay").addEventListener("click", () => {
    if (S.busy) {
      toast("A relay is running. Stop it before starting a new one.", "error");
      return;
    }
    resetView();
  });
  $("refresh-history").addEventListener("click", loadHistory);
  $("open-settings").addEventListener("click", openSettings);
  $("close-settings").addEventListener("click", closeSettings);
  ui.settings.addEventListener("click", (event) => {
    if (event.target === ui.settings) closeSettings();
  });
  $("focus-dismiss").addEventListener("click", hideFocus);
  $("error-dismiss").addEventListener("click", hideError);
  ui.focusButton.addEventListener("click", async () => {
    try {
      await call("open_sites");
    } catch (error) {
      toast(error.message, "error");
    }
  });

  ui.prompt.addEventListener("input", autoGrow);
  ui.prompt.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendPrompt();
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !ui.settings.hidden) closeSettings();
  });

  ui.reuse.addEventListener("change", () => updateSetting("reuse_chat", ui.reuse.checked));
  $("set-reuse").addEventListener("change", (event) => {
    ui.reuse.checked = event.target.checked;
    updateSetting("reuse_chat", event.target.checked);
  });
  $("set-notifications").addEventListener("change", (event) => {
    S.notifications = event.target.checked;
    updateSetting("notifications", event.target.checked);
    window.relay.appAction("set-notifications", event.target.checked);
  });
  $("set-tray").addEventListener("change", (event) => {
    S.minimizeToTray = event.target.checked;
    updateSetting("minimize_to_tray", event.target.checked);
    window.relay.appAction("set-minimize-to-tray", event.target.checked);
  });
  $("set-login").addEventListener("change", async (event) => {
    try {
      await call("settings", { patch: { launch_at_login: event.target.checked } });
      await window.relay.appAction("set-launch-at-login", event.target.checked);
      S.settings.launch_at_login = event.target.checked;
    } catch (error) {
      toast(error.message, "error");
    }
  });
  $("set-sounds").addEventListener("change", (event) => {
    S.sounds = event.target.checked;
    updateSetting("sounds", event.target.checked);
    if (event.target.checked) playSound("complete");
  });
  $("set-background").addEventListener("change", (event) => {
    S.backgroundMode = event.target.checked;
    updateSetting("background_mode", event.target.checked);
    toast(
      event.target.checked
        ? "Background mode on — applies the next time Chrome starts (use Restart engine if Chrome is already open)."
        : "Background mode off — Gemini turns will use a focused Chrome window again."
    );
  });

  $("set-chat-rounds").addEventListener("change", (event) => {
    S.chatMaxRounds = Math.max(1, Math.min(6, Number(event.target.value) || 3));
    S.chatRoundsLimit = S.chatMaxRounds;
    updateSetting("chat_max_rounds", S.chatMaxRounds);
    renderAppMode();
  });
  $("set-chat-seconds").addEventListener("change", (event) => {
    S.chatMaxSeconds = Math.max(
      30,
      Math.min(7200, Number(event.target.value) || 600)
    );
    updateSetting("chat_max_seconds", S.chatMaxSeconds);
    event.target.value = String(S.chatMaxSeconds);
  });
  $("set-chat-consensus").addEventListener("change", (event) => {
    S.chatStopOnConsensus = event.target.checked;
    updateSetting("chat_stop_on_consensus", event.target.checked);
    renderAppMode();
  });

  $("mode-hydrogen").addEventListener("change", (event) =>
    saveMapping("hydrogen", event.target.value)
  );
  $("mode-neon").addEventListener("change", (event) =>
    saveMapping("neon", event.target.value)
  );
  $("discover-modes").addEventListener("click", discoverModes);
  $("check-models").addEventListener("click", checkModels);
  $("open-sites").addEventListener("click", async () => {
    try {
      await call("open_sites");
      toast("Model tabs are open in Chrome.", "ok");
    } catch (error) {
      toast(error.message, "error");
    }
  });
  $("restart-engine").addEventListener("click", async () => {
    if (
      S.busy &&
      !confirm(
        "A relay is running. Restarting the engine will interrupt it. Continue?"
      )
    ) {
      return;
    }
    closeSettings();
    setEngine("starting", "Restarting engine…");
    S.busy = false;
    updateComposer();
    try {
      await window.relay.appAction("restart-sidecar");
      await reconnect();
      toast("Engine restarted.", "ok");
    } catch (error) {
      toast(error.message, "error");
    }
  });
  $("quit-app").addEventListener("click", () => window.relay.appAction("quit"));

  window.relay.onEvent((message) => {
    if (!message || !message.event) return;
    handleEvent(message.event, message.data || {});
  });
}

function updateSetting(key, value) {
  S.settings[key] = value;
  call("settings", { patch: { [key]: value } }).catch((error) =>
    toast(error.message, "error")
  );
}

function openSettings() {
  ui.settings.hidden = false;
  updateSettingsControls();
  renderMapping();
}

function closeSettings() {
  ui.settings.hidden = true;
}

async function waitForEngine(attempts = 50) {
  for (let i = 0; i < attempts; i += 1) {
    try {
      await call("ping");
      return true;
    } catch (error) {
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
  }
  return false;
}

async function reconnect() {
  setEngine("starting", "Reconnecting…");
  const alive = await waitForEngine(60);
  if (!alive) {
    setEngine("error", "Engine stopped");
    toast("The relay engine did not come back. Reopen the app.", "error");
    return;
  }
  try {
    const state = await call("state");
    applyState(state);
    S.busy = Boolean(state.busy);
    const previous = S.conversationId;
    clearTranscript();
    await loadHistory();
    // A restart must not blank the conversation the user was reading; the
    // engine's crash recovery has already finalised any interrupted turn.
    if (previous) await openConversation(previous);
  } catch (error) {
    toast(error.message, "error");
  }
}

async function boot() {
  wire();
  renderModeControls();
  updateMeta();
  autoGrow();
  try {
    const alive = await waitForEngine();
    if (!alive) throw new Error("The relay engine did not start.");
    const state = await call("state");
    applyState(state);
    await loadHistory();
    S.booted = true;
  } catch (error) {
    setEngine("error", "Engine unavailable");
    toast(error.message, "error");
  }
}

boot();
