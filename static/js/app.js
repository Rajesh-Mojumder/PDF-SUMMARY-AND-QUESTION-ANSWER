/* ── State ───────────────────────────────────────────────── */
const API = '/api/v1';
let token = localStorage.getItem('pdfbot_token') || null;
let sessionId = null;

/* ── Utility ─────────────────────────────────────────────── */
function $(id) { return document.getElementById(id); }

function showScreen(name) {
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
  $(name + '-screen').classList.add('active');
}

function setStatus(label, type = 'idle') {
  const el = $('status-badge');
  el.textContent = '● ' + label;
  el.className = 'status-badge ' + type;
}

function showLoginError(msg) {
  const el = $('login-error');
  el.textContent = msg;
  el.classList.remove('hidden');
}

/* ── Auth ─────────────────────────────────────────────────── */
async function login() {
  const username = $('username').value.trim();
  const password = $('password').value.trim();
  if (!username || !password) return showLoginError('Please enter credentials.');

  try {
    const res = await fetch(`${API}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    const data = await res.json();
    if (!res.ok) return showLoginError(data.error || 'Login failed');

    token = data.token;
    localStorage.setItem('pdfbot_token', token);
    showScreen('app');
  } catch (e) {
    showLoginError('Cannot reach server. Is Flask running?');
  }
}

function logout() {
  token = null;
  sessionId = null;
  localStorage.removeItem('pdfbot_token');
  showScreen('login');
}

/* ── Auto-login if token exists ───────────────────────────── */
window.addEventListener('DOMContentLoaded', () => {
  if (token) showScreen('app');
  else showScreen('login');

  ['username', 'password'].forEach(id => {
    $(id).addEventListener('keydown', e => { if (e.key === 'Enter') login(); });
  });

  const zone = $('upload-zone');
  zone.addEventListener('click', () => $('file-input').click());
  zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('drag-over'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));
  zone.addEventListener('drop', e => {
    e.preventDefault(); zone.classList.remove('drag-over');
    const file = e.dataTransfer.files[0];
    if (file) uploadFile(file);
  });
});

/* ── File Upload ──────────────────────────────────────────── */
function handleFileSelect(event) {
  const file = event.target.files[0];
  if (file) uploadFile(file);
}

async function uploadFile(file) {
  setStatus('Uploading…', 'busy');
  const formData = new FormData();
  formData.append('file', file);

  try {
    const res = await fetch(`${API}/upload`, {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + token },
      body: formData,
    });

    if (res.status === 401) { logout(); return; }
    const data = await res.json();
    if (!res.ok) { setStatus('Upload failed', 'error'); addBotMsg('⚠️ ' + (data.error || 'Upload failed')); return; }

    sessionId = data.session_id;

    $('doc-name').textContent = data.document_info.filename;
    $('doc-meta').textContent = `${data.document_info.num_pages} page(s) · ${(data.document_info.char_count / 1000).toFixed(1)}k chars`;
    $('doc-info').classList.remove('hidden');

    $('chat-title').textContent = data.document_info.filename;
    $('session-id-badge').textContent = 'Session: ' + sessionId.slice(0, 8) + '…';
    $('session-id-badge').classList.remove('hidden');

    $('question-input').disabled = false;
    $('send-btn').disabled = false;
    $('question-input').focus();

    setStatus('Ready', 'ready');

    $('messages').innerHTML = '';
    addBotMsg(
      `✅ <strong>${data.document_info.filename}</strong> loaded (${data.document_info.num_pages} page(s)).<br/>` +
      `Ask me anything, click <em>Summarize</em>, or type a fact like <em>"Rajesh is a faculty at CUB"</em> to remember it.`
    );

  } catch (e) {
    setStatus('Error', 'error');
    addBotMsg('⚠️ Network error during upload.');
  }
}

/* ── Summarize ────────────────────────────────────────────── */
async function requestSummary() {
  if (!sessionId) return;
  setStatus('Summarizing…', 'busy');
  addUserMsg('📋 Summarize this document');
  showTyping();

  try {
    const res = await fetch(`${API}/summarize/${sessionId}`, {
      headers: { Authorization: 'Bearer ' + token },
    });
    removeTyping();
    if (res.status === 401) { logout(); return; }
    const data = await res.json();
    if (!res.ok) { setStatus('Error', 'error'); addBotMsg('⚠️ ' + (data.error || 'Summarization failed')); return; }

    addBotMsg('📋 <strong>Summary:</strong><br/>' + data.summary, 'summary');
    setStatus('Ready', 'ready');
  } catch (e) {
    removeTyping();
    setStatus('Error', 'error');
    addBotMsg('⚠️ Network error.');
  }
}

/* ── View Memory ──────────────────────────────────────────── */
async function viewMemory() {
  if (!sessionId) return addBotMsg('ℹ️ No active session.');
  try {
    const res = await fetch(`${API}/memory/${sessionId}`, {
      headers: { Authorization: 'Bearer ' + token },
    });
    const data = await res.json();
    if (!res.ok) return addBotMsg('⚠️ Could not fetch memory.');
    if (data.count === 0) {
      addBotMsg('🧠 <strong>Memory:</strong> No facts stored yet.');
    } else {
      const rows = data.memory.map(
        m => `<li><strong>${m.subject}</strong>: ${m.facts.join(', ')}</li>`
      ).join('');
      addBotMsg(`🧠 <strong>Memory (${data.count} fact${data.count > 1 ? 's' : ''}):</strong><ul>${rows}</ul>`);
    }
  } catch (e) {
    addBotMsg('⚠️ Network error.');
  }
}

/* ── Q&A ──────────────────────────────────────────────────── */
async function sendQuestion() {
  const input = $('question-input');
  const question = input.value.trim();
  if (!question || !sessionId) return;

  input.value = '';
  addUserMsg(question);
  showTyping();
  setStatus('Thinking…', 'busy');

  try {
    const res = await fetch(`${API}/ask/${sessionId}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: 'Bearer ' + token,
      },
      body: JSON.stringify({ question }),
    });
    removeTyping();
    if (res.status === 401) { logout(); return; }
    const data = await res.json();
    if (!res.ok) { setStatus('Error', 'error'); addBotMsg('⚠️ ' + (data.error || 'Error')); return; }

    // Show answer cleanly — NO confidence scores, NO source tags
    if (data.memory_action) {
      addBotMsg(data.answer, 'memory-action');
    } else {
      addBotMsg(data.answer, data.found ? '' : 'not-found');
    }

    setStatus('Ready', 'ready');
  } catch (e) {
    removeTyping();
    setStatus('Error', 'error');
    addBotMsg('⚠️ Network error.');
  }
}

/* ── Message helpers ──────────────────────────────────────── */
function addUserMsg(text) {
  const msgs = $('messages');
  msgs.innerHTML += `
    <div class="msg-row user">
      <div class="avatar user">👤</div>
      <div class="bubble user">${text}</div>
    </div>`;
  msgs.scrollTop = msgs.scrollHeight;
}

function addBotMsg(html, extraClass = '') {
  const msgs = $('messages');
  msgs.innerHTML += `
    <div class="msg-row">
      <div class="avatar bot">🤖</div>
      <div class="bubble bot ${extraClass}">${html}</div>
    </div>`;
  msgs.scrollTop = msgs.scrollHeight;
}

function showTyping() {
  const msgs = $('messages');
  msgs.innerHTML += `
    <div class="msg-row typing" id="typing-indicator">
      <div class="avatar bot">🤖</div>
      <div class="bubble bot">
        <div class="dot"></div><div class="dot"></div><div class="dot"></div>
      </div>
    </div>`;
  msgs.scrollTop = msgs.scrollHeight;
}

function removeTyping() {
  const el = $('typing-indicator');
  if (el) el.remove();
}
