/* MalCrypt UI logic */
const $ = (id) => document.getElementById(id);
const api = window.pywebview?.api;

/* ---------------- tabs ---------------- */
document.querySelectorAll('.tab').forEach(t => {
  t.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
    document.querySelectorAll('.panel').forEach(x => x.classList.remove('active'));
    t.classList.add('active');
    $('tab-' + t.dataset.tab).classList.add('active');
  });
});

/* ---------------- core code viewer ---------------- */
function renderCode(el, src) {
  // dim the nop-soup, light up the working ops
  el.innerHTML = src.replace(/[<]/g, '&lt;').replace(/[>]/g, '&gt;')
    .replace(/[jp*/vo]/g, m => `<span class="hl">${m}</span>`);
}

function loadCore() {
  api.core_source().then(src => {
    renderCode($('vm-code'), src);
    renderCode($('modal-code'), src);
  });
  api.core_info && api.core_info();
}

$('btn-core').addEventListener('click', () => $('modal').classList.remove('hidden'));
$('modal-close').addEventListener('click', () => $('modal').classList.add('hidden'));
$('modal').addEventListener('click', e => {
  if (e.target === $('modal')) $('modal').classList.add('hidden');
});

/* ---------------- live vm widget ---------------- */
const fmt = n => n.toLocaleString('ru-RU');
function pushStats(st) {
  $('m-cycles').textContent = fmt(st.steps || 0);
  $('m-crz').textContent = fmt((st.op_counts || {}).crz || 0);
  $('m-out').textContent = fmt((st.op_counts || {}).out || 0);
  $('m-in').textContent = fmt((st.op_counts || {}).in || 0);
  $('m-a').textContent = st.a ?? 0;
  $('m-c').textContent = st.c ?? 0;
  $('m-d').textContent = st.d ?? 0;
  $('m-op').textContent = st.last_op || '—';
}
window.addEventListener('mlc', e => {
  const {event, data} = e.detail;
  if (event === 'vm') {
    pushStats(data);
    $('live-dot').classList.add('on');
    clearTimeout(window._dotT);
    window._dotT = setTimeout(() => $('live-dot').classList.remove('on'), 900);
  }
});

/* ---------------- text tab ---------------- */
function setStatus(id, msg, cls) {
  const el = $(id);
  el.textContent = msg;
  el.className = 'status' + (cls ? ' ' + cls : '');
}

async function doText(mode) {
  const text = $('inp').value;
  const key = $('key').value;
  if (!key) return setStatus('text-status', 'ошибка: введите ключ', 'err');
  if (mode === 'decrypt' && !text.trim())
    return setStatus('text-status', 'ошибка: вставьте payload', 'err');
  $('btn-enc').disabled = $('btn-dec').disabled = true;
  setStatus('text-status', 'VM исполняет троичный цикл…');
  const r = mode === 'encrypt'
    ? await api.encrypt_text(text, key)
    : await api.decrypt_text(text, key);
  $('btn-enc').disabled = $('btn-dec').disabled = false;
  if (!r.ok) {
    $('out').value = '';
    return setStatus('text-status', 'ошибка: ' + r.error, 'err');
  }
  $('out').value = r.result;
  if (mode === 'decrypt') $('inp').value = r.result;
  setStatus('text-status',
    (mode === 'encrypt' ? 'зашифровано' : 'расшифровано') +
    ' · симметричный поток MTK-1 через VM Malbolge', 'ok');
}
$('btn-enc').addEventListener('click', () => doText('encrypt'));
$('btn-dec').addEventListener('click', () => doText('decrypt'));
$('btn-copy').addEventListener('click', () => {
  navigator.clipboard.writeText($('out').value)
    .then(() => setStatus('text-status', 'результат скопирован_', 'ok'));
});
$('key-eye').addEventListener('click', () => {
  $('key').type = $('key').type === 'password' ? 'text' : 'password';
});

/* ---------------- files tab ---------------- */
let picked = null;

async function doFile(mode) {
  const key = $('key-f').value;
  if (!picked) return setStatus('file-status', 'ошибка: выберите файл', 'err');
  if (!key) return setStatus('file-status', 'ошибка: введите ключ', 'err');
  $('btn-fenc').disabled = $('btn-fdec').disabled = true;
  setStatus('file-status', 'VM шифрует блоки через Malbolge…');
  const r = mode === 'encrypt'
    ? await api.encrypt_file(picked, key)
    : await api.decrypt_file(picked, key);
  $('btn-fenc').disabled = $('btn-fdec').disabled = false;
  if (!r.ok) return setStatus('file-status', 'ошибка: ' + r.error, 'err');
  setStatus('file-status', `${mode === 'encrypt' ? 'зашифровано' : 'расшифровано'}: ` +
    r.result.bytes + ' байт → ' + r.result.out, 'ok');
}
$('btn-pick').addEventListener('click', async () => {
  const r = await api.pick_open();
  if (r.ok) {
    picked = r.result;
    $('file-status').textContent = 'выбран файл: ' + picked;
  }
});
$('btn-fenc').addEventListener('click', () => doFile('encrypt'));
$('btn-fdec').addEventListener('click', () => doFile('decrypt'));

/* drag & drop (bytes go through the bridge) */
const dz = $('drop');
dz.addEventListener('dragover', e => { e.preventDefault(); dz.classList.add('drag'); });
dz.addEventListener('dragleave', () => dz.classList.remove('drag'));
dz.addEventListener('drop', async e => {
  e.preventDefault(); dz.classList.remove('drag');
  const f = e.dataTransfer.files[0];
  if (!f) return;
  const key = $('key-f').value;
  if (!key) return setStatus('file-status', 'ошибка: введите ключ', 'err');
  $('btn-fenc').disabled = $('btn-fdec').disabled = true;
  setStatus('file-status', 'чтение файла…');
  const buf = await f.arrayBuffer();
  const b64 = btoa(new Uint8Array(buf).reduce((s, b) => s + String.fromCharCode(b), ''));
  setStatus('file-status', 'VM шифрует блоки через Malbolge…');
  const r = await api.encrypt_bytes(f.name, b64, key);
  $('btn-fenc').disabled = $('btn-fdec').disabled = false;
  if (!r.ok) return setStatus('file-status', 'ошибка: ' + r.error, 'err');
  const save = await api.save_bytes(r.result.out_name, r.result.out_b64);
  setStatus('file-status', save.ok
    ? 'зашифровано: ' + r.result.bytes + ' байт → ' + save.result
    : 'результат не сохранён: ' + save.error, save.ok ? 'ok' : 'err');
});

/* ---------------- boot ---------------- */
window.addEventListener('pywebviewready', loadCore);
if (window.pywebview && window.pywebview.api) loadCore();
