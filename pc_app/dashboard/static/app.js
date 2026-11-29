const state = {
  oled: { view: 'face', expr: 'idle', gesture: 'none', gimmick: 'none', text: '', clock_text: '', date_text: '', timers: [], music: {} },
  timers: [],
  alarms: [],
  reminders: [],
  smart_home: { relays: [] },
  music: {},
  conversations: [],
  command_history: [],
  logs: [],
  clock: {},
};

const EXPRESSIONS = ['idle','listening','thinking','speaking','happy','love','sad','angry','surprised','confused','sleeping','error'];
const GESTURES = ['none','wink','look_left','look_right','look_up','look_down','nod'];
const GIMMICKS = ['none','heart_pop','confetti_sparkles','matrix_rain','glitch','sleep_yawn','starry_eyes','dizzy_spin','pet_happy'];

let ws = null;
let blinkPhase = 0;

// === Tabs ===
document.querySelectorAll('.tab').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById('tab-' + btn.dataset.tab).classList.add('active');
  });
});

// === API Helper ===
async function api(url, opts = {}) {
  const headers = opts.headers || {};
  if (!(opts.body instanceof FormData) && opts.body && typeof opts.body === 'string') {
    headers['Content-Type'] = 'application/json';
  }
  const res = await fetch(url, { ...opts, headers });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

// === Init & WebSocket ===
function buildOledChips() {
  const eBox = document.getElementById('oled-expr-chips');
  EXPRESSIONS.forEach(e => {
    const b = document.createElement('button');
    b.className = 'chip'; b.textContent = e;
    b.onclick = () => sendOled({ view: 'face', expr: e, gesture: 'none', gimmick: 'none' });
    eBox.appendChild(b);
  });
  const gBox = document.getElementById('oled-gesture-chips');
  GESTURES.forEach(g => {
    const b = document.createElement('button');
    b.className = 'chip'; b.textContent = g;
    b.onclick = () => sendOled({ view: 'face', gesture: g });
    gBox.appendChild(b);
  });
  const mBox = document.getElementById('oled-gimmick-chips');
  GIMMICKS.forEach(m => {
    const b = document.createElement('button');
    b.className = 'chip'; b.textContent = m;
    b.onclick = () => sendOled({ view: 'face', gimmick: m });
    mBox.appendChild(b);
  });
}

function connectWS() {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  ws = new WebSocket(`${proto}//${location.host}/ws/dashboard`);
  ws.onopen = () => document.getElementById('ws-dot').classList.add('online');
  ws.onclose = () => {
    document.getElementById('ws-dot').classList.remove('online');
    setTimeout(connectWS, 2000);
  };
  ws.onmessage = ev => {
    const msg = JSON.parse(ev.data);
    handleEvent(msg.type, msg.data);
  };
}

function handleEvent(type, data) {
  if (type === 'snapshot') {
    if (data.bot_status) renderBotStatus(data.bot_status);
    if (data.oled_state) { state.oled = data.oled_state; renderOledLabels(); }
  } else if (type === 'bot_status') {
    renderBotStatus(data);
  } else if (type === 'oled_state') {
    state.oled = data; renderOledLabels();
  } else if (type === 'audio_level') {
    document.getElementById('audio-meter-fill').style.width = `${data.level || 0}%`;
    document.getElementById('audio-meter-val').textContent = `${data.level || 0}%`;
  } else if (type === 'smart_home') {
    state.smart_home = data; renderSmartHome();
  } else if (type === 'timers') {
    state.timers = data; renderTimers();
  } else if (type === 'alarms') {
    state.alarms = data; renderAlarms();
  } else if (type === 'reminders') {
    state.reminders = data; renderReminders();
  } else if (type === 'music') {
    state.music = data; renderMusic();
  } else if (type === 'conversations') {
    state.conversations = data; renderChat();
  } else if (type === 'command_result') {
    refreshChatAndHistory();
  } else if (type === 'alert') {
    if (data.kind === 'alarm') {
      document.getElementById('alarm-banner').classList.remove('hidden');
      document.getElementById('alarm-banner-text').textContent = data.message;
    }
  } else if (type === 'log') {
    state.logs.push(data);
    if (state.logs.length > 150) state.logs.shift();
    renderLogs();
  }
}

async function refreshState() {
  const s = await api('/api/state');
  state.clock = s.clock;
  state.oled = s.oled_state;
  state.smart_home = s.smart_home;
  state.music = s.music;
  state.timers = s.timers;
  state.alarms = s.alarms;
  state.reminders = s.reminders;
  state.conversations = s.conversations;
  state.command_history = s.command_history;
  state.logs = s.logs || [];

  renderClock();
  renderBotStatus(s.bot_status);
  renderOledLabels();
  renderSmartHome();
  renderMusic(s.speakers);
  renderTimers();
  renderAlarms();
  renderReminders();
  renderChat();
  renderCommandHistory();
  renderNetwork(s.network, s.bot_status);
  renderConfig(s.config, s.capabilities);
  renderLogs();
  if (s.active_alarm) {
    document.getElementById('alarm-banner').classList.remove('hidden');
    document.getElementById('alarm-banner-text').textContent = `Alarm: ${s.active_alarm.label}`;
  }
}

async function refreshChatAndHistory() {
  const s = await api('/api/state');
  state.conversations = s.conversations;
  state.command_history = s.command_history;
  renderChat();
  renderCommandHistory();
}

// === Renderers ===
function renderClock() {
  document.getElementById('top-clock').textContent = state.clock.time || '--:--';
  document.getElementById('home-clock').textContent = state.clock.time_with_seconds || state.clock.time || '--:--';
  document.getElementById('home-date').textContent = `${state.clock.day || ''}, ${state.clock.date || ''} (${state.clock.timezone || ''})`;
}

function renderBotStatus(b) {
  const pill = document.getElementById('pill-bot');
  pill.textContent = b.connected ? 'C3: Online' : 'C3: Offline';
  pill.classList.toggle('on', !!b.connected);
  document.getElementById('home-bot-status').textContent = b.connected ? `Online (${b.ip})` : 'Offline';
  document.getElementById('dev-c3-conn').textContent = b.connected ? 'Connected' : 'Offline';
  document.getElementById('dev-c3-id').textContent = b.device_id || '--';
  document.getElementById('dev-c3-ip').textContent = b.ip || '--';
  document.getElementById('dev-c3-rssi').textContent = b.rssi != null ? `${b.rssi} dBm` : '--';
  document.getElementById('dev-c3-fw').textContent = b.firmware_version || '--';
  document.getElementById('dev-c3-acks').textContent = `${b.commands_sent || 0} / ${b.acks_received || 0}`;
  document.getElementById('dev-c3-seen').textContent = b.last_seen || '--';
}

function renderOledLabels() {
  const txt = `view: ${state.oled.view} • expr: ${state.oled.expr}` +
    (state.oled.gesture && state.oled.gesture !== 'none' ? ` • gesture: ${state.oled.gesture}` : '') +
    (state.oled.gimmick && state.oled.gimmick !== 'none' ? ` • gimmick: ${state.oled.gimmick}` : '');
  document.getElementById('home-oled-label').textContent = txt;
  document.getElementById('oled-status-line').textContent = txt;
}

function renderSmartHome() {
  const sh = state.smart_home;
  const pill = document.getElementById('pill-lights');
  const onCount = (sh.relays || []).filter(r => r.is_on).length;
  pill.textContent = `Lights: ${onCount}/4 ON`;
  pill.classList.toggle('on', onCount > 0);
  document.getElementById('home-light-status').textContent = sh.simulate ? 'Simulator Ready' : (sh.online ? 'Online' : 'Offline');
  document.getElementById('smarthome-node-meta').textContent =
    `Mode: ${sh.simulate ? 'Virtual Simulator' : 'ESP8266 LAN HTTP'} • ${sh.online ? 'Online' : 'Offline'} • ${sh.node_url || ''}`;
  document.getElementById('light-node-url').value = sh.node_url || '';
  document.getElementById('light-node-sim').checked = !!sh.simulate;

  const grid = document.getElementById('relay-grid');
  grid.innerHTML = '';
  (sh.relays || []).forEach(r => {
    const div = document.createElement('div');
    div.className = `relay-card ${r.is_on ? 'active' : ''}`;
    div.innerHTML = `
      <div>
        <strong>CH${r.channel}: ${r.name.replaceAll('_', ' ')}</strong>
        <div class="muted">GPIO${r.gpio} • ${r.is_on ? 'ON' : 'OFF'}</div>
      </div>
      <div class="row gap-sm">
        <button class="btn ${r.is_on ? 'danger' : 'ok'}" onclick="setRelay(${r.channel}, '${r.is_on ? 'off' : 'on'}')">${r.is_on ? 'Turn OFF' : 'Turn ON'}</button>
      </div>`;
    grid.appendChild(div);
  });
}

function renderMusic(speakers) {
  const m = state.music || {};
  document.getElementById('music-title').textContent = m.title || 'Nothing playing';
  document.getElementById('music-artist').textContent = m.artist || '--';
  document.getElementById('music-provider-badge').textContent = m.provider || 'youtube';
  if (m.volume != null) {
    document.getElementById('music-volume').value = m.volume;
    document.getElementById('vol-val').textContent = m.volume;
  }
  if (Array.isArray(speakers)) {
    const sel = document.getElementById('speaker-select');
    sel.innerHTML = '';
    speakers.forEach(sp => {
      const opt = document.createElement('option');
      opt.value = sp; opt.textContent = sp;
      if (sp === m.speaker) opt.selected = true;
      sel.appendChild(opt);
    });
  }
}

function fmtSec(sec) {
  const s = Math.max(0, Number(sec || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2,'0')}:${String(r).padStart(2,'0')}`;
}

function renderTimers() {
  const box = document.getElementById('timers-list');
  box.innerHTML = state.timers.length ? '' : '<div class="muted">No active timers.</div>';
  state.timers.forEach(t => {
    const div = document.createElement('div');
    div.className = 'item-row';
    div.innerHTML = `
      <div>
        <strong>${t.label}</strong>
        <div class="muted">${fmtSec(t.remaining_sec)} • ${t.status}</div>
      </div>
      <div class="row gap-sm">
        ${t.status === 'running'
          ? `<button class="btn small" onclick="timerAction('${t.id}','pause')">Pause</button>`
          : `<button class="btn small primary" onclick="timerAction('${t.id}','resume')">Resume</button>`}
        <button class="btn small" onclick="timerAction('${t.id}','reset')">Reset</button>
        <button class="btn small danger" onclick="timerAction('${t.id}','cancel')">Cancel</button>
      </div>`;
    box.appendChild(div);
  });
}

function renderAlarms() {
  const box = document.getElementById('alarms-list');
  box.innerHTML = state.alarms.length ? '' : '<div class="muted">No alarms set.</div>';
  state.alarms.forEach(a => {
    const div = document.createElement('div');
    div.className = 'item-row';
    const days = (a.repeat_days || []).length ? a.repeat_days.join(', ') : 'One-time';
    div.innerHTML = `
      <div>
        <strong>${a.time_hhmm} — ${a.label}</strong>
        <div class="muted">${days} • ${a.enabled ? 'Enabled' : 'Disabled'}</div>
      </div>
      <div class="row gap-sm">
        <button class="btn small" onclick="toggleAlarm('${a.id}', ${!a.enabled})">${a.enabled ? 'Disable' : 'Enable'}</button>
        <button class="btn small danger" onclick="deleteAlarm('${a.id}')">Delete</button>
      </div>`;
    box.appendChild(div);
  });
}

function renderReminders() {
  const box = document.getElementById('reminders-list');
  box.innerHTML = state.reminders.length ? '' : '<div class="muted">No reminders yet.</div>';
  state.reminders.forEach(r => {
    const div = document.createElement('div');
    div.className = 'item-row';
    div.innerHTML = `
      <div>
        <strong style="${r.completed ? 'text-decoration:line-through;opacity:0.6' : ''}">${r.text}</strong>
        <div class="muted">${r.remind_at} ${r.completed ? '• Done' : ''}</div>
      </div>
      <div class="row gap-sm">
        <button class="btn small ok" onclick="toggleReminder('${r.id}', ${!r.completed})">${r.completed ? 'Undo' : 'Done'}</button>
        <button class="btn small danger" onclick="deleteReminder('${r.id}')">Delete</button>
      </div>`;
    box.appendChild(div);
  });
}

function renderChat() {
  const feed = document.getElementById('chat-feed');
  feed.innerHTML = '';
  (state.conversations || []).forEach(c => {
    const div = document.createElement('div');
    div.className = `msg ${c.role}`;
    const badge = c.role === 'assistant' ? `<div class="meta">${c.source_type === 'web_search' ? 'Web Search' : 'AI'} • ${c.expression || 'idle'}</div>` : '';
    let srcHtml = '';
    if (Array.isArray(c.sources) && c.sources.length) {
      srcHtml = '<div class="sources-list"><strong>Sources:</strong>' +
        c.sources.slice(0, 4).map(s => `<a href="${s.url}" target="_blank" rel="noopener">${s.title || s.url}</a>`).join('') +
        '</div>';
    }
    div.innerHTML = `${badge}<div>${escapeHtml(c.content)}</div>${srcHtml}`;
    feed.appendChild(div);
  });
  feed.scrollTop = feed.scrollHeight;
}

function renderCommandHistory() {
  const box = document.getElementById('cmd-history-list');
  box.innerHTML = '';
  (state.command_history || []).slice(0, 15).forEach(h => {
    const div = document.createElement('div');
    div.className = 'item-row';
    div.innerHTML = `<div><strong>${escapeHtml(h.transcript)}</strong><div class="muted">${h.intent} → ${h.module}</div></div><span class="pill">${h.source}</span>`;
    box.appendChild(div);
  });
}

function renderNetwork(net, bot) {
  if (!net) return;
  document.getElementById('net-dashboard-url').textContent = net.dashboard_url || '--';
  document.getElementById('net-ws-url').textContent = net.ws_bot_url || '--';
  document.getElementById('net-all-ips').textContent = (net.lan_ips || []).join(', ');
  if (bot) renderBotStatus(bot);
}

function renderConfig(cfg, caps) {
  if (!cfg) return;
  document.getElementById('home-ai-provider').textContent = caps ? caps.ai_provider : cfg.llm_provider;
  document.getElementById('sys-timezone').value = cfg.timezone || 'Asia/Kolkata';
  document.getElementById('sys-clock24').checked = !!cfg.clock_24h;
  document.getElementById('sys-llm').value = cfg.llm_provider || 'offline';
  document.getElementById('sys-tts-voice').value = cfg.tts_voice || '';
  document.getElementById('sys-search').value = cfg.search_provider || 'duckduckgo';

  if (cfg.voice) {
    document.getElementById('voice-mode').value = cfg.voice.activation_mode || 'ptt';
    document.getElementById('voice-wake-word').value = cfg.voice.wake_word || 'hey bot';
    document.getElementById('voice-vad-threshold').value = cfg.voice.vad_threshold || 450;
    document.getElementById('vad-val').textContent = cfg.voice.vad_threshold || 450;
  }
  if (cfg.oled) {
    document.getElementById('oled-brightness').value = cfg.oled.brightness || 200;
    document.getElementById('oled-bright-val').textContent = cfg.oled.brightness || 200;
    document.getElementById('oled-speed').value = cfg.oled.animation_speed || 1.0;
    document.getElementById('oled-speed-val').textContent = cfg.oled.animation_speed || 1.0;
    document.getElementById('oled-idle-face').value = cfg.oled.idle_face || 'idle';
    document.getElementById('oled-sleep-timeout').value = cfg.oled.sleep_timeout_sec ?? 120;
  }
}

function renderLogs() {
  const box = document.getElementById('logs-box');
  box.innerHTML = (state.logs || []).slice(-100).map(l =>
    `<div class="log-line log-${l.level}">[${(l.timestamp || '').slice(11,19)}] ${l.level}: ${escapeHtml(l.message)}</div>`
  ).join('');
  box.scrollTop = box.scrollHeight;
}

function escapeHtml(s) {
  return String(s || '').replace(/[&<>"']/g, c => ({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c]));
}

// === Actions ===
async function runCmd(text) {
  const speak = document.getElementById('chat-speak-toggle')?.checked ?? true;
  await api('/api/chat', { method: 'POST', body: JSON.stringify({ text, speak, source: 'dashboard' }) });
  await refreshState();
}

async function sendQuickCommand(e) {
  e.preventDefault();
  const inp = document.getElementById('quick-cmd-input');
  if (!inp.value.trim()) return;
  const t = inp.value; inp.value = '';
  await runCmd(t);
}

async function sendChat(e) {
  e.preventDefault();
  const inp = document.getElementById('chat-input');
  if (!inp.value.trim()) return;
  const t = inp.value; inp.value = '';
  await runCmd(t);
}

async function clearChat() {
  await api('/api/chat/history', { method: 'DELETE' });
}

function toggleBrowserSpeech() {
  const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Rec) return alert('Browser speech recognition not supported here; use Record Browser Mic or text input.');
  const rec = new Rec();
  rec.lang = 'en-US';
  rec.onresult = ev => {
    document.getElementById('chat-input').value = ev.results[0][0].transcript;
    sendChat(new Event('submit'));
  };
  rec.start();
}

let mediaRec = null;
async function toggleBrowserAudioUpload() {
  const btn = document.getElementById('record-browser-btn');
  if (mediaRec && mediaRec.state === 'recording') {
    mediaRec.stop();
    btn.textContent = 'Record Browser Mic';
    return;
  }
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const chunks = [];
  mediaRec = new MediaRecorder(stream);
  mediaRec.ondataavailable = e => chunks.push(e.data);
  mediaRec.onstop = async () => {
    const blob = new Blob(chunks, { type: 'audio/webm' });
    const fd = new FormData();
    fd.append('file', blob, 'browser_mic.webm');
    await api('/api/voice/upload', { method: 'POST', body: fd });
    stream.getTracks().forEach(t => t.stop());
  };
  mediaRec.start();
  btn.textContent = 'Stop Recording';
}

async function pttStart() { await api('/api/voice/ptt/start', { method: 'POST' }); }
async function pttStop() { await api('/api/voice/ptt/stop', { method: 'POST' }); }

async function saveVoiceSettings() {
  await api('/api/system/config', {
    method: 'PATCH',
    body: JSON.stringify({
      voice: {
        activation_mode: document.getElementById('voice-mode').value,
        wake_word: document.getElementById('voice-wake-word').value,
        vad_threshold: Number(document.getElementById('voice-vad-threshold').value),
      },
    }),
  });
  alert('Voice settings saved');
}

async function sendOled(payload) {
  await api('/api/oled/command', { method: 'POST', body: JSON.stringify(payload) });
}

async function sendOledText(e) {
  e.preventDefault();
  const txt = document.getElementById('oled-custom-text').value.trim();
  if (!txt) return;
  await sendOled({ view: 'text', expr: 'happy', text: txt, duration_ms: 5000 });
}

async function saveOledConfig() {
  await api('/api/oled/config', {
    method: 'POST',
    body: JSON.stringify({
      brightness: Number(document.getElementById('oled-brightness').value),
      animation_speed: Number(document.getElementById('oled-speed').value),
      idle_face: document.getElementById('oled-idle-face').value,
      sleep_timeout_sec: Number(document.getElementById('oled-sleep-timeout').value),
    }),
  });
}

async function setRelay(channel, action) {
  await api('/api/smart_home/relay', { method: 'POST', body: JSON.stringify({ channel, action }) });
}
async function pollLightNode() {
  await api('/api/smart_home/poll', { method: 'POST' });
}
async function saveLightNodeConfig() {
  await api('/api/system/config', {
    method: 'PATCH',
    body: JSON.stringify({
      light_node_url: document.getElementById('light-node-url').value.trim(),
      light_node_simulate: document.getElementById('light-node-sim').checked,
    }),
  });
  await pollLightNode();
}

async function searchMusic(e) {
  e.preventDefault();
  const q = document.getElementById('music-search-input').value.trim();
  const provider = document.getElementById('music-search-provider').value;
  if (!q) return;
  const res = await api(`/api/music/search?q=${encodeURIComponent(q)}&provider=${provider}`);
  const box = document.getElementById('music-results');
  box.innerHTML = '';
  (res.results || []).forEach(t => {
    const div = document.createElement('div');
    div.className = 'item-row';
    div.innerHTML = `<div><strong>${escapeHtml(t.title)}</strong><div class="muted">${escapeHtml(t.artist)}</div></div>`;
    const btn = document.createElement('button');
    btn.className = 'btn small primary'; btn.textContent = 'Play';
    btn.onclick = () => api('/api/music/play', { method: 'POST', body: JSON.stringify({ track: t }) });
    div.appendChild(btn);
    box.appendChild(div);
  });
}
async function musicCtrl(action) { await api('/api/music/control', { method: 'POST', body: JSON.stringify({ action }) }); }
async function setVolume(v) { await api('/api/music/control', { method: 'POST', body: JSON.stringify({ action: 'volume', volume: Number(v) }) }); }
async function selectSpeaker(speaker) { await api('/api/music/speaker', { method: 'POST', body: JSON.stringify({ speaker }) }); }

async function createTimer(e) {
  e.preventDefault();
  const mins = Number(document.getElementById('timer-mins').value || 0);
  const secs = Number(document.getElementById('timer-secs').value || 0);
  const total = mins * 60 + secs;
  if (total <= 0) return;
  const label = document.getElementById('timer-label').value.trim() || `${mins}m Timer`;
  await api('/api/timers', { method: 'POST', body: JSON.stringify({ duration_sec: total, label }) });
}
async function timerAction(id, action) { await api(`/api/timers/${id}`, { method: 'POST', body: JSON.stringify({ action }) }); }

async function createAlarm(e) {
  e.preventDefault();
  const time_hhmm = document.getElementById('alarm-time').value;
  const label = document.getElementById('alarm-label').value.trim() || 'Alarm';
  const repeat_days = Array.from(document.querySelectorAll('#alarm-days-picker input:checked')).map(c => c.value);
  await api('/api/alarms', { method: 'POST', body: JSON.stringify({ time_hhmm, label, repeat_days }) });
}
async function toggleAlarm(id, enabled) { await api(`/api/alarms/${id}`, { method: 'PATCH', body: JSON.stringify({ enabled }) }); }
async function deleteAlarm(id) { await api(`/api/alarms/${id}`, { method: 'DELETE' }); }
async function snoozeAlarm() { await api('/api/alarms/snooze', { method: 'POST' }); document.getElementById('alarm-banner').classList.add('hidden'); }
async function stopAlarm() { await api('/api/alarms/stop', { method: 'POST' }); document.getElementById('alarm-banner').classList.add('hidden'); }

async function createReminder(e) {
  e.preventDefault();
  const text = document.getElementById('reminder-text').value.trim();
  const remind_at = document.getElementById('reminder-at').value;
  await api('/api/reminders', { method: 'POST', body: JSON.stringify({ text, remind_at }) });
  document.getElementById('reminder-text').value = '';
}
async function toggleReminder(id, completed) { await api(`/api/reminders/${id}`, { method: 'PATCH', body: JSON.stringify({ completed }) }); }
async function deleteReminder(id) { await api(`/api/reminders/${id}`, { method: 'DELETE' }); }

async function saveSystemConfig() {
  await api('/api/system/config', {
    method: 'PATCH',
    body: JSON.stringify({
      timezone: document.getElementById('sys-timezone').value.trim(),
      clock_24h: document.getElementById('sys-clock24').checked,
      llm_provider: document.getElementById('sys-llm').value,
      tts_voice: document.getElementById('sys-tts-voice').value.trim(),
      search_provider: document.getElementById('sys-search').value,
    }),
  });
  await refreshState();
}

async function testTTS() {
  const text = document.getElementById('test-tts-input').value.trim();
  await api('/api/system/test_tts', { method: 'POST', body: JSON.stringify({ text, speak: true }) });
}

function copyDashboardUrl() {
  const u = document.getElementById('net-dashboard-url').textContent;
  navigator.clipboard?.writeText(u);
}

// === Live 128x64 OLED Canvas Mirror Animation ===
function drawOledFrame(canvas) {
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const w = canvas.width, h = canvas.height;
  const sx = w / 128, sy = h / 64;
  ctx.fillStyle = '#020617';
  ctx.fillRect(0, 0, w, h);

  const o = state.oled;
  const t = performance.now() / 1000 * (o.animation_speed || 1);
  ctx.fillStyle = '#38bdf8';
  ctx.strokeStyle = '#38bdf8';

  if (o.view === 'clock') {
    ctx.font = `bold ${Math.round(18 * sy)}px monospace`;
    ctx.textAlign = 'center';
    ctx.fillText(state.clock.time || o.clock_text || '12:00', w / 2, h * 0.52);
    ctx.font = `${Math.round(8 * sy)}px sans-serif`;
    ctx.fillText(state.clock.short_date || o.date_text || '', w / 2, h * 0.78);
    return;
  }

  if (o.view === 'timer' && state.timers.length) {
    const tm = state.timers[0];
    ctx.font = `bold ${Math.round(18 * sy)}px monospace`;
    ctx.textAlign = 'center';
    ctx.fillText(fmtSec(tm.remaining_sec), w / 2, h * 0.5);
    ctx.font = `${Math.round(8 * sy)}px sans-serif`;
    ctx.fillText(tm.label || 'Timer', w / 2, h * 0.75);
    return;
  }

  if (o.view === 'text' && o.text) {
    ctx.font = `${Math.round(9 * sy)}px sans-serif`;
    ctx.textAlign = 'center';
    ctx.fillText(o.text.slice(0, 26), w / 2, h * 0.45);
    ctx.fillText(o.text.slice(26, 52), w / 2, h * 0.68);
    return;
  }

  // Procedural Eyes
  const blink = (Math.sin(t * 1.3) > 0.96);
  let eyeH = blink ? 2 : 22;
  let dx = 0, dy = 0;
  if (o.gesture === 'look_left') dx = -6;
  if (o.gesture === 'look_right') dx = 6;
  if (o.gesture === 'look_up' || o.expr === 'thinking') dy = -4;
  if (o.gesture === 'look_down') dy = 4;

  const drawEye = (cx, cy, isLeft) => {
    const winkClose = (o.gesture === 'wink' && !isLeft);
    if (o.expr === 'sleeping' || winkClose || blink) {
      ctx.lineWidth = 3 * sx;
      ctx.beginPath();
      ctx.arc(cx, cy, 10 * sx, 0.15 * Math.PI, 0.85 * Math.PI);
      ctx.stroke();
      return;
    }
    if (o.expr === 'happy' || o.expr === 'love') {
      ctx.lineWidth = 3 * sx;
      ctx.beginPath();
      ctx.arc(cx, cy + 4 * sy, 11 * sx, 1.15 * Math.PI, 1.85 * Math.PI);
      ctx.stroke();
      return;
    }
    const ew = (o.expr === 'surprised' ? 20 : 18) * sx;
    const eh = (o.expr === 'surprised' ? 26 : eyeH) * sy;
    ctx.beginPath();
    ctx.roundRect(cx - ew / 2 + dx * sx, cy - eh / 2 + dy * sy, ew, eh, 6 * sx);
    ctx.fill();
  };

  drawEye(w * 0.34, h * 0.46, true);
  drawEye(w * 0.66, h * 0.46, false);

  if (o.expr === 'speaking') {
    for (let i = -2; i <= 2; i++) {
      const bh = (3 + Math.abs(Math.sin(t * 10 + i)) * 8) * sy;
      ctx.fillRect(w / 2 + i * 7 * sx - 2 * sx, h * 0.82 - bh / 2, 4 * sx, bh);
    }
  }
  if (o.gimmick === 'matrix_rain') {
    ctx.font = `${Math.round(7 * sy)}px monospace`;
    for (let i = 0; i < 8; i++) {
      ctx.fillText(((Math.floor(t * 8) + i) % 2).toString(), (12 + i * 15) * sx, ((t * 35 + i * 19) % 64) * sy);
    }
  }
}

function animLoop() {
  drawOledFrame(document.getElementById('oled-preview-home'));
  drawOledFrame(document.getElementById('oled-preview-main'));
  requestAnimationFrame(animLoop);
}

buildOledChips();
connectWS();
refreshState();
setInterval(() => {
  api('/api/health').catch(() => {});
  if (state.clock) renderClock();
}, 15000);
requestAnimationFrame(animLoop);
