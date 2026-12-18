/* MalCrypt UI logic (v1.1.1)
 * The pywebview bridge is injected AFTER the page loads, so we never cache
 * window.pywebview.api: every access goes through getApi(), the boot overlay
 * waits for the bridge (with retry), and every call is guarded so buttons
 * always come back.  This fixes the "core loading forever / endless
 * encryption" freeze of 1.0.0.
 */
const $ = (id) => document.getElementById(id);

/* ---------------- i18n ----------------
 * Translation tables live in ui/i18n.js (window.MLC_I18N).
 */
const I18N = window.MLC_I18N || { en: {}, ru: {} };
let LANG = 'en';
try {
  LANG = localStorage.getItem('mlc-lang') ||
    ((navigator.language || 'en').toLowerCase().startsWith('ru') ? 'ru' : 'en');
} catch (e) { /* storage disabled: keep default */ }

const t = (k) => (I18N[LANG] && I18N[LANG][k]) || I18N.en[k] || k;
const fmt = (n) => Number(n || 0).toLocaleString(LANG === 'ru' ? 'ru-RU' : 'en-US');

function applyLang() {
  document.documentElement.lang = LANG;
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const v = t(el.dataset.i18n);
    if (el.dataset.i18n.endsWith('.drop')) el.innerHTML = v;  // has <br>
    else el.textContent = v;
  });
  document.querySelectorAll('[data-i18n-ph]').forEach(el => {
    el.placeholder = t(el.dataset.i18nPh);
  });
  $('lang-en').classList.toggle('active', LANG === 'en');
  $('lang-ru').classList.toggle('active', LANG === 'ru');
  setStatus('text-status', 'st.ready');
  setStatus('file-status', 'st.fileReady');
}

$('lang-en').addEventListener('click', () => { LANG = 'en'; persistLang(); });
$('lang-ru').addEventListener('click', () => { LANG = 'ru'; persistLang(); });
function persistLang() {
  try { localStorage.setItem('mlc-lang', LANG); } catch (e) { /* ignore */ }
  applyLang();
}

/* ---------------- status & progress ---------------- */
function setStatus(id, key, cls) {
  const el = $(id);
  el.textContent = t(key);
  el.className = 'status' + (cls ? ' ' + cls : '');
}
function setError(id, msg) {
  const el = $(id);
  el.textContent = msg;
  el.className = 'status err';
}

const timers = {};
function progressShow(which, label) {
  if (timers[which] && timers[which].iv) clearInterval(timers[which].iv);
  $('p-' + which).classList.remove('hidden');
  $('pe-' + which).textContent = '';
  timers[which] = { t0: Date.now(), label, finished: false, iv: null };
  timers[which].iv = setInterval(() => {
    const tm = timers[which];
    if (!tm || tm.finished) { clearInterval(timers[which].iv); return; }
    const s = (Date.now() - tm.t0) / 1000;
    $('pe-' + which).textContent = '· ' + s.toFixed(1) + 's';
  }, 100);
}
function progressUpdate(which, pct) {
  $('pf-' + which).style.width = pct + '%';
  $('pp-' + which).textContent = pct + '%';
}
function progressDone(which) {
  progressUpdate(which, 100);
  const s = ((Date.now() - (timers[which] ? timers[which].t0 : Date.now())) / 1000);
  if (timers[which]) timers[which].finished = true;
  clearInterval(timers[which] && timers[which].iv);
  setTimeout(() => $('p-' + which).classList.add('hidden'), 600);
  return s.toFixed(1);
}
function progressFail(which) {
  if (timers[which]) timers[which].finished = true;
  clearInterval(timers[which] && timers[which].iv);
  $('p-' + which).classList.add('hidden');
}

/* ---------------- bridge ---------------- */
const getApi = () => window.pywebview && window.pywebview.api;
let ready = false;

async function callApi(fnName, ...args) {
  const api = getApi();
  if (!api || typeof api[fnName] !== 'function')
    throw new Error('bridge not ready');
  return api[fnName](...args);
}

/* Every bridge round-trip ends in the WinForms UI thread; a wedged one
 * used to leave the boot overlay up forever (1.1.8). Each call now gets
 * a deadline, and boot degrades to the explicit RETRY screen instead. */
function withTimeout(promise, ms = 10000) {
  let timer;
  const timeout = new Promise((_, rej) => {
    timer = setTimeout(() => rej(new Error('bridge timeout ' + ms + ' ms')), ms);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

async function boot() {
  $('boot').classList.remove('hidden');
  $('boot-retry').classList.add('hidden');
  $('boot-msg').textContent = t('boot.loading');
  const t0 = Date.now();
  while (Date.now() - t0 < 30000) {
    try {
      if (getApi() && typeof getApi().app_version === 'function') {
        const v = await getApi().app_version();
        if (v) { $('ver').textContent = 'v' + v; break; }
      }
    } catch (e) { /* not yet */ }
    await new Promise(r => setTimeout(r, 200));
  }
  if (!(getApi() && typeof getApi().core_source === 'function')) {
    $('boot-msg').textContent = t('boot.failed');
    $('boot-retry').classList.remove('hidden');
    return;                       // stay on overlay; retry re-runs boot()
  }
  ready = true;
  // the core listing is fetched lazily on first modal open (1.1.8): boot
  // must not queue a heavy bridge round-trip while the bridge is young
  try { showVmStatus(await withTimeout(callApi('vm_state'))); }
  catch (e) { /* cosmetic */ }
  $('boot').classList.add('hidden');
  // flips Python->JS pushes on and closes the boot race with init_vm
  try { await withTimeout(callApi('ui_ready'), 15000); }
  catch (e) { /* pushes stay off; operations still work */ }
  try { showVmStatus(await withTimeout(callApi('vm_state'))); }
  catch (e) { /* cosmetic */ }
}

/* ---------------- VM activity log ---------------- */
const vmLog = {
  runs: 0,
  lastPct: {},
  push(text, cls) {
    const el = $('vm-log');
    const line = document.createElement('div');
    line.className = 'vl' + (cls ? ' ' + cls : '');
    line.textContent = text;
    el.appendChild(line);
    while (el.children.length > 80) el.removeChild(el.firstChild);
    el.scrollTop = el.scrollHeight;
  },
  idle() { this.push(t('vm.idle')); },
};

/* ---------------- core code viewer (modal) ---------------- */
function renderCode(el, src) {
  // dim the nop-soup, light up the working ops
  el.innerHTML = src.replace(/[<]/g, '&lt;').replace(/[>]/g, '&gt;')
    .replace(/[jp*/vo]/g, m => `<span class="hl">${m}</span>`);
}

async function loadCore() {
  try {
    const src = await callApi('core_source');
    if (!src) throw new Error('empty core');
    renderCode($('modal-code'), src);
    const chars = fmt(src.replace(/\n/g, '').length);
    vmLog.push(`[${t('vm.coreLoaded')}] cipher_core.mal · ${chars} chars · block 512 B`, 'sys');
    vmLog.idle();
  } catch (e) {
    $('modal-code').textContent = t('st.coreErr') + e.message;
    vmLog.push(t('st.coreErr') + e.message, 'warn');
  }
}

let coreRequested = false;
$('btn-core').addEventListener('click', () => {
  $('modal').classList.remove('hidden');
  if (!coreRequested) { coreRequested = true; loadCore(); }
});
$('modal-close').addEventListener('click', () => $('modal').classList.add('hidden'));
$('modal').addEventListener('click', e => {
  if (e.target === $('modal')) $('modal').classList.add('hidden');
});

/* ---------------- tabs ---------------- */
document.querySelectorAll('.tab').forEach(tl => {
  tl.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
    document.querySelectorAll('.panel').forEach(x => x.classList.remove('active'));
    tl.classList.add('active');
    $('tab-' + tl.dataset.tab).classList.add('active');
  });
});

/* ---------------- live vm widget ---------------- */
function pushStats(st) {
  $('m-cycles').textContent = fmt(st.steps || 0);
  $('m-crz').textContent = fmt((st.op_counts || {}).crz || 0);
  $('m-out').textContent = fmt((st.op_counts || {}).out || 0);
  $('m-in').textContent = fmt((st.op_counts || {}).in || 0);
  $('m-a').textContent = fmt(st.a ?? 0);
  $('m-c').textContent = fmt(st.c ?? 0);
  $('m-d').textContent = fmt(st.d ?? 0);
  $('m-op').textContent = st.last_op || '—';
  vmLog.runs += 1;
  vmLog.push(
    `${t('vm.run')} #${vmLog.runs} · ${fmt(st.steps || 0)} ${t('vm.cyc')} · ` +
    `${t('vm.outB')} ${fmt((st.op_counts || {}).out || 0)} ${t('vm.unit')} · ` +
    `A ${fmt(st.a ?? 0)} / C ${fmt(st.c ?? 0)} / D ${fmt(st.d ?? 0)} · ` +
    `op ${st.last_op || '—'}`, 'ok');
}
/* ---------------- vm init status (1.1.5) ---------------- */
let vmStatusState = '';
function showVmStatus(st) {
  if (!st || st.state === vmStatusState) return;   // dedup boot-query/push races
  if (st.state === 'loading') vmLog.push(t('vm.bgInit'), 'sys');
  else if (st.state === 'ready') {
    const sfx = st.secs != null ? ` · ${st.secs}s` : '';
    vmLog.push(t('vm.ready') + sfx, 'sys');
  } else if (st.state === 'error') vmLog.push(t('vm.initErr') + st.error, 'warn');
  vmStatusState = st.state;
}

window.addEventListener('mlc', e => {
  const { event, data } = e.detail || {};
  if (event === 'vm' && data) {
    pushStats(data);
    $('live-dot').classList.add('on');
    clearTimeout(window._dotT);
    window._dotT = setTimeout(() => $('live-dot').classList.remove('on'), 900);
  } else if (event === 'vmstatus' && data) {
    showVmStatus(data);
  } else if (event === 'progress' && data) {
    const which = data.label === 'file' ? 'file' : 'text';
    const tm = timers[which];
    // a late-arriving event for an already finished operation must not
    // restart the elapsed-seconds timer (the "infinite counter" bug)
    if (tm && tm.finished) return;
    const total = data.total || 0, done = data.done || 0;
    if ($('p-' + which).classList.contains('hidden')) {
      if (total && done >= total) return;     // terminal event, bar already hidden
      progressShow(which, data.label);
    }
    progressUpdate(which, data.pct || 0);
    // log 10% milestones only, so the console stays readable
    const pct = Math.floor((data.pct || 0) / 10) * 10;
    if (vmLog.lastPct[which] !== pct && pct > 0 && pct < 100) {
      vmLog.lastPct[which] = pct;
      vmLog.push(`${which} · ${pct}%`);
    }
  }
});

/* ---------------- text tab ---------------- */
async function doText(mode) {
  if (!ready) return setError('text-status', t('st.bridgeErr') + 'boot incomplete');
  const text = $('inp').value;
  const key = $('key').value;
  if (!key) return setStatus('text-status', 'st.needKey', 'err');
  if (mode === 'encrypt' && !text) return setStatus('text-status', 'st.needText', 'err');
  if (mode === 'decrypt' && !text.trim()) return setStatus('text-status', 'st.needPayload', 'err');
  $('btn-enc').disabled = $('btn-dec').disabled = true;
  progressShow('text');
  setStatus('text-status', 'st.vmRun');
  try {
    const r = mode === 'encrypt'
      ? await callApi('encrypt_text', text, key)
      : await callApi('decrypt_text', text, key);
    const secs = progressDone('text');
    if (!r.ok) {
      $('out').value = '';
      progressFail('text');
      const msg = /checksum/.test(r.error || '') ? t('st.wrongPw') : r.error;
      if (r.cancelled) setStatus('text-status', 'st.cancelled', 'err');
      else setError('text-status', 'error: ' + msg);
      return;
    }
    $('out').value = r.result;
    setStatus('text-status',
      t(mode === 'encrypt' ? 'st.encrypted' : 'st.decrypted') +
      ' · ' + t('st.done') + secs + 's · ' + t('st.mtsc'), 'ok');
  } catch (e) {
    progressFail('text');
    setError('text-status', t('st.bridgeErr') + e.message);
  } finally {
    $('btn-enc').disabled = $('btn-dec').disabled = false;
  }
}
$('btn-enc').addEventListener('click', () => doText('encrypt'));
$('btn-dec').addEventListener('click', () => doText('decrypt'));
$('btn-cancel-t').addEventListener('click', async () => {
  try { await callApi('cancel_text'); } catch (e) { /* ignore */ }
});
$('btn-copy').addEventListener('click', () => {
  navigator.clipboard.writeText($('out').value)
    .then(() => setStatus('text-status', 'st.copied', 'ok'));
});
function bindEye(btnId, inputId) {
  $(btnId).addEventListener('click', () => {
    const el = $(inputId);
    el.type = el.type === 'password' ? 'text' : 'password';
  });
}
bindEye('key-eye', 'key');
bindEye('key-eye-f', 'key-f');

/* ---------------- files tab ---------------- */
let picked = null;        // path chosen through the dialog
let dropped = null;       // {name, b64} read from a drag&drop
let lastBytes = null;     // {name, b64} waiting to be saved

async function doFile(mode) {
  if (!ready) return setError('file-status', t('st.bridgeErr') + 'boot incomplete');
  const key = $('key-f').value;
  if (!picked && !dropped) return setStatus('file-status', 'st.needFile', 'err');
  if (!key) return setStatus('file-status', 'st.needKey', 'err');
  $('btn-fenc').disabled = $('btn-fdec').disabled = true;
  progressShow('file');
  setStatus('file-status', 'st.vmFile');
  try {
    let r, name = picked || (dropped && dropped.name);
    if (picked) {
      r = mode === 'encrypt'
        ? await callApi('encrypt_file', picked, key)
        : await callApi('decrypt_file', picked, key);
    } else {
      r = mode === 'encrypt'
        ? await callApi('encrypt_bytes', dropped.name, dropped.b64, key)
        : await callApi('decrypt_bytes', dropped.name, dropped.b64, key);
    }
    const secs = progressDone('file');
    if (!r.ok) {
      progressFail('file');
      if (r.cancelled) setStatus('file-status', 'st.cancelled', 'err');
      else setError('file-status', 'error: ' +
        (/checksum/.test(r.error || '') ? t('st.wrongPw') : r.error));
      return;
    }
    if (r.result.out) {                       // disk-to-disk path
      lastBytes = null;
      setStatus('file-status',
        `${t(mode === 'encrypt' ? 'st.encrypted' : 'st.decrypted')}: ` +
        r.result.bytes + ' B → ' + r.result.out + ` · ${secs}s`, 'ok');
    } else {                                  // bytes path -> save dialog
      lastBytes = { name: r.result.out_name, b64: r.result.out_b64 };
      const save = await callApi('save_bytes', lastBytes.name, lastBytes.b64);
      setStatus('file-status', save.ok
        ? t('st.savedTo') + save.result + ` · ${secs}s`
        : t('st.saveCancelled'), save.ok ? 'ok' : 'err');
    }
  } catch (e) {
    progressFail('file');
    setError('file-status', t('st.bridgeErr') + e.message);
  } finally {
    $('btn-fenc').disabled = $('btn-fdec').disabled = false;
  }
}
$('btn-pick').addEventListener('click', async () => {
  try {
    const r = await callApi('pick_open');
    if (r.ok) {
      picked = r.result; dropped = null; lastBytes = null;
      $('dz-file').classList.remove('hidden');
      $('dz-file').textContent = t('st.chosen') + picked;
      setStatus('file-status', 'st.fileReady');
    }
  } catch (e) { setError('file-status', t('st.bridgeErr') + e.message); }
});
$('btn-fdec').addEventListener('click', () => doFile('decrypt'));
$('btn-fenc').addEventListener('click', () => doFile('encrypt'));
$('btn-cancel-f').addEventListener('click', async () => {
  try { await callApi('cancel_file'); } catch (e) { /* ignore */ }
});

/* drag & drop = choose the file; user presses encrypt/decrypt after */
const dz = $('drop');
dz.addEventListener('dragover', e => { e.preventDefault(); dz.classList.add('drag'); });
dz.addEventListener('dragleave', () => dz.classList.remove('drag'));
dz.addEventListener('drop', async e => {
  e.preventDefault(); dz.classList.remove('drag');
  const f = e.dataTransfer.files[0];
  if (!f) return;
  picked = null; lastBytes = null;
  setStatus('file-status', 'st.reading');
  try {
    const buf = await f.arrayBuffer();
    let bin = '';
    const u8 = new Uint8Array(buf);
    for (let i = 0; i < u8.length; i += 0x8000)
      bin += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
    dropped = { name: f.name, b64: btoa(bin) };
    $('dz-file').classList.remove('hidden');
    $('dz-file').textContent = t('st.chosen') + f.name +
      ' (' + fmt(u8.length) + ' B)';
    setStatus('file-status', 'st.fileReady');
  } catch (err) {
    setError('file-status', t('st.bridgeErr') + err.message);
  }
});

/* ---------------- boot ---------------- */
$('boot-retry').addEventListener('click',
  () => window.location.reload());   // fresh navigation: re-injects the bridge (1.1.9)
window.addEventListener('pywebviewready', boot);
if (window.pywebview && window.pywebview.api) boot();
else setTimeout(() => {                       // event may have fired pre-script
  if (!ready && window.pywebview && window.pywebview.api) boot();
}, 50);
applyLang();