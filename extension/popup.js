// 寫台文擴充功能 popup：干焦寫 storage.local；應用佇 controller（背景）做。
(function () {
'use strict';
const api = globalThis.browser ?? globalThis.chrome;
const $ = (id) => document.getElementById(id);

const KEYS = ['enabled', 'scheme', 'full_romanization', 'poj_mode', 'prediction'];
const DEFAULTS = { enabled: false, scheme: 'phah_taibun', full_romanization: 0, poj_mode: 0, prediction: 1 };

async function refresh() {
  const s = { ...DEFAULTS, ...(await api.storage.local.get(KEYS)) };
  $('state').textContent = s.enabled ? '啟用中（拍台文）' : '關起來';
  const t = $('toggle');
  t.classList.toggle('on', s.enabled);
  t.setAttribute('aria-checked', String(s.enabled));
  $('scheme').value = s.scheme;
  $('full_romanization').value = String(s.full_romanization);
  $('poj_mode').value = String(s.poj_mode);
  $('prediction').value = String(s.prediction);
}

// 引擎狀態：controller 的 ping 會等引擎部署好才回（第一擺約數十秒）
function checkEngine() {
  const el = $('engine-status');
  el.className = 'status warn';
  el.textContent = '引擎準備中（第一擺約數十秒）…';
  Promise.resolve(api.runtime.sendMessage({ to: 'engine', name: 'ping', args: [] })).then((r) => {
    if (r && r.ok) { el.className = 'status'; el.textContent = '引擎已經準備好。'; }
    else { el.className = 'status bad'; el.textContent = `引擎錯誤：${r?.error || '無回應'}`; }
  }, (e) => {
    el.className = 'status bad';
    el.textContent = `引擎錯誤：${e?.message || e}`;
  });
}

// 目前這頁有 content script 無：無回應就提醒重新整理（剛裝的擴充功能毋會注入已經開的分頁）
function checkPage() {
  Promise.resolve(api.tabs.query({ active: true, currentWindow: true }))
    .then(([tab]) => (tab ? api.tabs.sendMessage(tab.id, { to: 'content' }) : null))
    .then((r) => { $('reload-hint').hidden = Boolean(r && r.ok); })
    .catch(() => { $('reload-hint').hidden = false; });
}

$('toggle').addEventListener('click', async () => {
  const { enabled } = await api.storage.local.get('enabled');
  await api.storage.local.set({ enabled: !enabled });
});
$('scheme').addEventListener('change', (ev) => api.storage.local.set({ scheme: ev.target.value }));
$('full_romanization').addEventListener('change', (ev) =>
  api.storage.local.set({ full_romanization: Number(ev.target.value) }));
$('poj_mode').addEventListener('change', (ev) =>
  api.storage.local.set({ poj_mode: Number(ev.target.value) }));
$('prediction').addEventListener('change', (ev) =>
  api.storage.local.set({ prediction: Number(ev.target.value) }));

api.storage.onChanged.addListener((changes, area) => {
  if (area === 'local' && KEYS.some((k) => k in changes)) refresh();
});

api.commands?.getAll?.().then((cmds) => {
  const c = (cmds || []).find((x) => x.name === 'toggle-ime');
  if (c?.shortcut) $('shortcut').textContent = c.shortcut;
}).catch(() => {});

// Firefox 的快捷鍵佇附加元件管理頁改，毋是 chrome://extensions/shortcuts
if (typeof browser !== 'undefined' && !globalThis.chrome?.offscreen) {
  $('shortcut-where').textContent = 'Firefox 會使佇 about:addons → 齒輪 → 管理擴充套件快捷鍵改。';
}

refresh().catch(console.error);
checkEngine();
checkPage();
})();
