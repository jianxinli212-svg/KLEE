// KLEE extension service worker: relays detected links to the local KLEE API
const PORTS = [17890, 17891, 17892, 17893, 17894, 17895];
let cachedPort = 17890;

async function findKlee() {
  for (const p of [cachedPort, ...PORTS.filter((x) => x !== cachedPort)]) {
    try {
      const r = await fetch(`http://127.0.0.1:${p}/api/ping`, { cache: 'no-store' });
      if (!r.ok) continue;
      const j = await r.json();
      if (j && j.ok && j.app === 'KLEE') {
        cachedPort = p;
        return `http://127.0.0.1:${p}`;
      }
    } catch (_) {}
  }
  return null;
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.type === 'klee-send') {
    (async () => {
      const base = await findKlee();
      if (!base) return sendResponse({ ok: false, error: 'KLEE 未运行' });
      try {
        const r = await fetch(base + '/api/quick', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text: msg.text }),
        });
        const j = await r.json();
        sendResponse(Object.assign({ ok: r.ok }, j));
      } catch (_) {
        sendResponse({ ok: false, error: 'KLEE 未运行' });
      }
    })();
    return true;
  }
  return false;
});

chrome.action.onClicked.addListener(async () => {
  const base = (await findKlee()) || `http://127.0.0.1:${cachedPort}`;
  chrome.tabs.create({ url: base + '/' });
});
