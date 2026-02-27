// ─── CONFIG ───────────────────────────────────
const API = 'http://localhost:8000';
const OWNER_ID = '11111111-1111-1111-1111-111111111111'; // demo user

let currentMode = 'personal';
let memories    = [];
let graphNetwork = null;
let graphNodes   = new vis.DataSet([]);
let graphEdges   = new vis.DataSet([]);

// ─── NODE COLORS by type ──────────────────────
const NODE_COLORS = {
  Memory:   { background: '#1E3A5F', border: '#3B82F6', font: { color: '#93C5FD' } },
  Person:   { background: '#2D1B69', border: '#8B5CF6', font: { color: '#C4B5FD' } },
  Place:    { background: '#064E3B', border: '#10B981', font: { color: '#6EE7B7' } },
  Artifact: { background: '#451A03', border: '#F59E0B', font: { color: '#FCD34D' } },
  default:  { background: '#1E293B', border: '#475569', font: { color: '#94A3B8' } },
};

const EMOTION_EMOJIS = {
  joy: '😄', nostalgia: '🌅', sadness: '💙', anxiety: '😰',
  pride: '🌟', tenderness: '🤍', neutral: '😶',
};

// ─── INIT GRAPH ───────────────────────────────
function initGraph() {
  const container = document.getElementById('memoryGraph');
  graphNetwork = new vis.Network(
    container,
    { nodes: graphNodes, edges: graphEdges },
    {
      nodes: {
        shape: 'dot', size: 14, font: { size: 11, color: '#94A3B8' },
        borderWidth: 2, shadow: { enabled: true, color: 'rgba(0,0,0,0.5)', size: 8 },
      },
      edges: {
        color: { color: 'rgba(255,255,255,0.12)', highlight: '#3B82F6' },
        font: { size: 9, color: '#475569' },
        arrows: { to: { enabled: true, scaleFactor: 0.5 } },
        smooth: { type: 'continuous' },
      },
      physics: { stabilization: { iterations: 80 }, barnesHut: { gravitationalConstant: -3000 } },
      interaction: { tooltipDelay: 200 },
    }
  );
}

// ─── ADD GRAPH NODE ───────────────────────────
function addGraphNode(id, label, type, edgeFromId = null, edgeLabel = '') {
  const colors = NODE_COLORS[type] || NODE_COLORS.default;
  if (!graphNodes.get(id)) {
    graphNodes.add({ id, label: label.slice(0, 20), ...colors, title: `${type}: ${label}` });
  }
  if (edgeFromId) {
    graphEdges.add({ from: edgeFromId, to: id, label: edgeLabel });
  }
}

// ─── MEMORY ADDED → UPDATE GRAPH ─────────────
function addMemoryToGraph(result) {
  const mid = result.memory_id;
  const mLabel = result.emotion.primary + ' memory';
  addGraphNode(mid, mLabel, 'Memory');

  result.people.forEach(p => {
    addGraphNode(p.id, p.name || `${p.role} (?)`, 'Person', mid, 'RECALLS');
  });
  result.places.forEach((pl, i) => {
    addGraphNode(`${mid}_pl_${i}`, pl.label, 'Place', mid, 'TOOK_PLACE_AT');
  });
  result.artifacts.filter(a => a.significance === 'high').forEach((a, i) => {
    addGraphNode(`${mid}_ar_${i}`, a.label, 'Artifact', mid, 'CONTAINS');
  });
}

// ─── MEMORY CARD RENDER ───────────────────────
function renderMemoryCard(result, rawText, imageUrl) {
  const grid = document.getElementById('memoryGrid');
  const empty = grid.querySelector('.memory-empty');
  if (empty) empty.remove();

  const emo = result.emotion.primary;
  const emoji = EMOTION_EMOJIS[emo] || '🌿';
  const placeLabels = result.places.map(p => p.label).join(', ') || 'unknown place';
  const snippet = rawText ? rawText.slice(0, 80) + (rawText.length > 80 ? '…' : '')
                           : placeLabels;

  const card = document.createElement('div');
  card.className = 'memory-card';
  card.dataset.id = result.memory_id;
  card.innerHTML = `
    <div class="memory-card-header">
      <span class="memory-emotion-badge emotion-${emo}">${emoji} ${emo}</span>
      ${result.needs_review ? '<span class="needs-review-badge">⚠ Needs review</span>' : ''}
    </div>
    ${imageUrl ? `<img src="${imageUrl}" style="width:100%;border-radius:6px;margin-bottom:6px;max-height:100px;object-fit:cover"/>` : ''}
    <p class="memory-text">${snippet}</p>
    <div class="memory-tags">
      ${result.tags.slice(0,4).map(t => `<span class="memory-tag">${t}</span>`).join('')}
    </div>
    <div class="memory-meta">
      ${result.confidence ? `Confidence: ${Math.round(result.confidence * 100)}%` : ''}
      · ${result.places.length} place(s) · ${result.people.length} person/s
    </div>
  `;
  card.addEventListener('click', () => openModal(result, rawText, imageUrl));
  grid.prepend(card);

  // Update count
  memories.push(result);
  document.getElementById('memoryCount').textContent = `${memories.length} memor${memories.length === 1 ? 'y' : 'ies'}`;
}

// ─── MODAL ────────────────────────────────────
function openModal(result, rawText, imageUrl) {
  const body = document.getElementById('modalBody');
  const emo  = result.emotion.primary;

  body.innerHTML = `
    <h2 style="font-family:var(--serif);font-size:20px;color:var(--text)">
      ${EMOTION_EMOJIS[emo] || '🌿'} ${emo.charAt(0).toUpperCase() + emo.slice(1)} Memory
    </h2>
    ${imageUrl ? `<img src="${imageUrl}" style="width:100%;border-radius:8px;max-height:200px;object-fit:cover"/>` : ''}
    ${rawText ? `<p style="font-size:13px;color:var(--text-sec);line-height:1.6">"${rawText}"</p>` : ''}

    <div>
      <div class="modal-section-label">Confidence (Reka Vision)</div>
      <div class="confidence-bar">
        <div class="confidence-fill" style="width:${Math.round(result.confidence * 100)}%"></div>
      </div>
      <span style="font-size:11px;color:var(--text-muted)">${Math.round(result.confidence * 100)}%</span>
    </div>

    <div>
      <div class="modal-section-label">People detected</div>
      <div class="modal-entities">
        ${result.people.length ? result.people.map(p => `
          <span class="entity-chip chip-person" title="id:${p.id}">
            ${p.name || `${p.role} — unidentified`}
          </span>
        `).join('') : '<span style="font-size:12px;color:var(--text-muted)">None detected</span>'}
      </div>
      ${result.has_unidentified_people ? `
        <div class="label-input-row" style="margin-top:8px">
          <input class="label-input" id="labelName" placeholder="Name this person…"/>
          <button class="label-btn" onclick="labelPersonFromModal('${result.memory_id}',
            '${result.people.find(p=>!p.identified)?.id || ''}')">Label</button>
        </div>` : ''}
    </div>

    <div>
      <div class="modal-section-label">Places</div>
      <div class="modal-entities">
        ${result.places.map(p => `<span class="entity-chip chip-place">📍 ${p.label}</span>`).join('')}
      </div>
    </div>

    <div>
      <div class="modal-section-label">Objects found</div>
      <div class="modal-entities">
        ${result.artifacts.map(a =>
          `<span class="entity-chip chip-artifact">${a.significance === 'high' ? '⭐' : ''} ${a.label}</span>`
        ).join('') || '<span style="font-size:12px;color:var(--text-muted)">None</span>'}
      </div>
    </div>

    ${result.time_hint?.era ? `
      <div>
        <div class="modal-section-label">Time Hint</div>
        <span class="entity-chip chip-tag">📅 ${result.time_hint.era}${result.time_hint.season ? ' · ' + result.time_hint.season : ''}</span>
      </div>` : ''}

    ${result.recall_prompt ? `
      <div style="background:rgba(139,92,246,0.08);border:1px solid rgba(139,92,246,0.2);border-radius:8px;padding:12px">
        <div class="modal-section-label" style="color:#A78BFA;margin-bottom:6px">Recall Prompt</div>
        <p style="font-family:var(--serif);font-style:italic;font-size:15px;color:var(--text)">${result.recall_prompt}</p>
      </div>` : ''}
  `;

  document.getElementById('modalOverlay').classList.add('open');
}

document.getElementById('modalClose').addEventListener('click', () => {
  document.getElementById('modalOverlay').classList.remove('open');
});
document.getElementById('modalOverlay').addEventListener('click', (e) => {
  if (e.target === document.getElementById('modalOverlay'))
    document.getElementById('modalOverlay').classList.remove('open');
});

async function labelPersonFromModal(memoryId, personId) {
  const name = document.getElementById('labelName').value.trim();
  if (!name) return;
  await apiFetch('/memory/label-person', 'POST', { memory_id: memoryId, person_id: personId, name, owner_id: OWNER_ID });
  document.getElementById('modalOverlay').classList.remove('open');
  addInsight(`👤 You named someone in a memory: "${name}". Their node has been updated in your garden.`);
}

// ─── MODE SWITCHER ────────────────────────────
document.querySelectorAll('.mode-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.mode-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentMode = btn.dataset.mode;
    applyMode();
  });
});

function applyMode() {
  document.getElementById('recallPanel').style.display = currentMode === 'dementia' ? 'block' : 'none';
  document.getElementById('matchPanel').style.display  = currentMode === 'dating'   ? 'block' : 'none';
  if (currentMode === 'dating' && memories.length > 0) triggerDatingMatch();
}

// ─── ANALYZING ANIMATION ──────────────────────
function showAnalyzing() {
  document.getElementById('analyzingOverlay').style.display = 'block';
  const steps = document.querySelectorAll('.step');
  steps.forEach(s => s.classList.remove('active', 'done'));
  let i = 0;
  const interval = setInterval(() => {
    if (i > 0) steps[i-1].classList.replace('active', 'done');
    if (i < steps.length) { steps[i].classList.add('active'); i++; }
    else clearInterval(interval);
  }, 1200);
  return interval;
}

function hideAnalyzing() {
  document.querySelector('#analyzingOverlay').style.display = 'none';
}

// ─── IMAGE UPLOAD ─────────────────────────────
const dropZone  = document.getElementById('dropZone');
const fileInput = document.getElementById('fileInput');

dropZone.addEventListener('dragover',  (e) => { e.preventDefault(); dropZone.classList.add('dragover'); });
dropZone.addEventListener('dragleave', ()  => dropZone.classList.remove('dragover'));
dropZone.addEventListener('drop', (e) => {
  e.preventDefault(); dropZone.classList.remove('dragover');
  const files = e.dataTransfer.files;
  if (files.length) handleFiles(files);
});
dropZone.addEventListener('click', () => fileInput.click());
fileInput.addEventListener('change', (e) => handleFiles(e.target.files));

async function handleFiles(files) {
  for (const file of files) await processImageFile(file);
}

async function processImageFile(file) {
  const objectUrl = URL.createObjectURL(file);

  // Show preview in drop zone
  dropZone.classList.add('has-image');
  dropZone.innerHTML = `<img src="${objectUrl}" style="width:100%;max-height:180px;object-fit:cover;border-radius:8px"/>`;

  const interval = showAnalyzing();
  try {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('owner_id', OWNER_ID);
    formData.append('mode', currentMode);

    const result = await apiFormData('/memory/image', formData);
    clearInterval(interval);
    hideAnalyzing();
    renderMemoryCard(result, null, objectUrl);
    addMemoryToGraph(result);
    handleModeResult(result);
    addInsightsFromResult(result);
  } catch (err) {
    clearInterval(interval);
    hideAnalyzing();
    // Demo fallback — use mock result
    const mock = generateMockResult();
    renderMemoryCard(mock, null, objectUrl);
    addMemoryToGraph(mock);
    handleModeResult(mock);
    addInsightsFromResult(mock);
  }

  // Reset drop zone
  setTimeout(() => {
    dropZone.classList.remove('has-image');
    dropZone.innerHTML = `
      <div class="drop-icon">🖼️</div>
      <p class="drop-title">Drop another photo</p>
      <p class="drop-sub">or <label for="fileInput" class="file-label">browse files</label></p>`;
  }, 1500);
}

// ─── TEXT INPUT ───────────────────────────────
document.getElementById('submitText').addEventListener('click', async () => {
  const text = document.getElementById('textInput').value.trim();
  if (!text) return;

  const interval = showAnalyzing();
  document.getElementById('submitText').disabled = true;

  try {
    const result = await apiFetch('/memory/text', 'POST', {
      owner_id: OWNER_ID, text, mode: currentMode,
    });
    clearInterval(interval);
    hideAnalyzing();
    renderMemoryCard(result, text, null);
    addMemoryToGraph(result);
    handleModeResult(result);
    addInsightsFromResult(result);
  } catch {
    clearInterval(interval);
    hideAnalyzing();
    const mock = generateMockResult(text);
    renderMemoryCard(mock, text, null);
    addMemoryToGraph(mock);
    handleModeResult(mock);
    addInsightsFromResult(mock);
  }

  document.getElementById('textInput').value = '';
  document.getElementById('submitText').disabled = false;
});

// ─── MODE RESULT HANDLERS ──────────────────────
function handleModeResult(result) {
  if (currentMode === 'dementia' && result.recall_prompt) {
    document.getElementById('recallText').textContent = result.recall_prompt;
    document.getElementById('recallPanel').style.display = 'block';
  }
}

function markRecall(answer) {
  const panel = document.getElementById('recallPanel');
  panel.style.opacity = '0.5';
  setTimeout(() => { panel.style.opacity = '1'; }, 1500);
  addInsight(answer === 'yes'
    ? '✅ Recall confirmed — reinforcing this memory in the garden.'
    : '🤔 Recall unclear — memory flagged for caregiver follow-up.');
}

async function triggerDatingMatch() {
  const MATCH_OWNER = '22222222-2222-2222-2222-222222222222';
  try {
    const result = await apiFetch(`/match?owner_a=${OWNER_ID}&owner_b=${MATCH_OWNER}`);
    showMatchResult(result);
  } catch {
    showMatchResult({
      score: 0.73,
      shared: [{type:'Place',label:'beach'},{type:'Place',label:'park'},{type:'Artifact',label:'golden retriever'}],
      icebreaker: "You both treasure memories of beaches and golden dogs. That's a great place to start.",
    });
  }
}

function showMatchResult(result) {
  const panel = document.getElementById('matchPanel');
  panel.style.display = 'block';
  const body = document.getElementById('matchBody');
  const pct = Math.round(result.score * 100);
  body.innerHTML = `
    <div class="match-score-row">
      <span class="match-score-label">${pct}%</span>
      <div class="match-score-bar">
        <div class="match-score-fill" style="width:${pct}%"></div>
      </div>
    </div>
    <p class="match-icebreaker">"${result.icebreaker}"</p>
    <div class="match-shared">
      ${(result.shared||[]).map(s => `<span class="entity-chip chip-tag">${s.label}</span>`).join('')}
    </div>
  `;
}

// ─── INSIGHTS ─────────────────────────────────
function addInsightsFromResult(result) {
  if (result.emotion.primary !== 'neutral')
    addInsight(`${EMOTION_EMOJIS[result.emotion.primary] || '🌿'} <strong>${result.emotion.primary}</strong> is the dominant emotion in this memory (valence: ${result.emotion.valence > 0 ? '+' : ''}${result.emotion.valence.toFixed(2)}).`);

  if (result.has_unidentified_people)
    addInsight(`👤 ${result.people.filter(p=>!p.identified).length} unidentified person(s) found. Label them to grow your garden.`);

  if (result.time_hint?.era)
    addInsight(`📅 This memory appears to be from <strong>${result.time_hint.era}</strong>.`);

  const highArts = result.artifacts.filter(a => a.significance === 'high');
  if (highArts.length)
    addInsight(`⭐ Significant objects: ${highArts.map(a => a.label).join(', ')}.`);
}

function addInsight(text) {
  const body  = document.getElementById('insightsBody');
  const empty = body.querySelector('.insight-empty');
  if (empty) empty.remove();

  const card = document.createElement('div');
  card.className = 'insight-card';
  card.innerHTML = `<p class="insight-text">${text}</p>`;
  body.prepend(card);
}

// ─── API HELPERS ──────────────────────────────
async function apiFetch(path, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(`${API}${path}`, opts);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function apiFormData(path, formData) {
  const res = await fetch(`${API}${path}`, { method: 'POST', body: formData });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

// ─── MOCK RESULT (demo fallback) ──────────────
let _mockIdx = 0;
const MOCK_RESULTS = [
  {
    memory_id: crypto.randomUUID(), status:'analyzed', confidence:0.91,
    emotion:{primary:'joy',valence:0.92},
    people:[{id:crypto.randomUUID(),role:'mother',name:'Mom',identified:true}],
    places:[{label:'backyard barbecue',type:'outdoor'}],
    artifacts:[{label:'birthday cake',significance:'high'},{label:'golden retriever',significance:'high'}],
    tags:['family','birthday','summer','celebration'],
    time_hint:{era:'1990s',season:'summer'},
    needs_review:false, has_unidentified_people:false,
    recall_prompt:"Do you remember the backyard barbecue? You had a wonderful time with Mom in the 1990s.",
  },
  {
    memory_id: crypto.randomUUID(), status:'analyzed', confidence:0.87,
    emotion:{primary:'nostalgia',valence:0.78},
    people:[{id:crypto.randomUUID(),role:'friend',name:null,identified:false}],
    places:[{label:'beach at sunset',type:'outdoor'}],
    artifacts:[{label:'surfboard',significance:'low'}],
    tags:['beach','sunset','friends','travel'],
    time_hint:{era:'2010s',season:'summer'},
    needs_review:false, has_unidentified_people:true,
    recall_prompt:"Do you remember the beach at sunset? You had a special moment there in the 2010s.",
  },
  {
    memory_id: crypto.randomUUID(), status:'needs_review', confidence:0.38,
    emotion:{primary:'tenderness',valence:0.65},
    people:[],
    places:[{label:'kitchen',type:'indoor'}],
    artifacts:[{label:'handwritten recipe',significance:'high'}],
    tags:['cooking','family','tradition'],
    time_hint:{era:'childhood',season:null},
    needs_review:true, has_unidentified_people:false,
    recall_prompt:null,
  },
];

function generateMockResult(text = null) {
  const result = { ...MOCK_RESULTS[_mockIdx % MOCK_RESULTS.length] };
  result.memory_id = crypto.randomUUID();
  if (text) result.tags = text.toLowerCase().split(' ').filter(w => w.length > 3).slice(0, 4);
  _mockIdx++;
  return result;
}

// ─── INIT ──────────────────────────────────────
window.addEventListener('DOMContentLoaded', () => {
  initGraph();
  applyMode();

  // Pre-seed one demo memory so garden isn't empty
  setTimeout(() => {
    const seed = generateMockResult();
    renderMemoryCard(seed, "I remember the summer barbecues at Grandma's house, the golden retriever always begging for cake.", null);
    addMemoryToGraph(seed);
    addInsightsFromResult(seed);
  }, 800);
});
