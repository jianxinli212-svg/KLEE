// KLEE extension service worker: relays detected links to local KLEE, or launches KLEE.exe via klee://
const PORTS = [17890, 17891, 17892, 17893, 17894, 17895];
let cachedPort = 17890;

async function findKlee(timeoutMs = 1200) {
  for (const p of [cachedPort, ...PORTS.filter((x) => x !== cachedPort)]) {
    try {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), timeoutMs);
      const r = await fetch(`http://127.0.0.1:${p}/api/ping`, { cache: 'no-store', signal: ctrl.signal });
      clearTimeout(timer);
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

async function sendToBase(base, text) {
  const r = await fetch(base + '/api/quick', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
  const j = await r.json();
  return { ok: r.ok, body: j };
}

// Launch KLEE through the klee:// protocol handler and clean up the temporary tab
// once KLEE comes up (or after a grace period if the user dismissed the prompt).
function launchViaProtocol(text) {
  return new Promise((resolve) => {
    const protoUrl = 'klee://send?text=' + encodeURIComponent(text);
    chrome.tabs.create({ url: protoUrl, active: true }, (tab) => {
      const tabId = tab && tab.id;
      let done = false;
      let tries = 0;
      const finish = (ok, extra) => {
        if (done) return;
        done = true;
        clearInterval(timer);
        if (tabId != null) {
          try { chrome.tabs.remove(tabId, () => void chrome.runtime.lastError); } catch (_) {}
        }
        resolve(Object.assign({ ok, launched: true }, extra || {}));
      };
      const timer = setInterval(async () => {
        tries += 1;
        const base = await findKlee(900);
        if (base) {
          // Protocol invocation already delivers the link to KLEE on startup;
          // give the running instance a tiny grace window on first boot.
          finish(true);
        } else if (tries >= 28) {
          finish(false, { error: '浏览器未允许打开 KLEE' });
        }
      }, 1000);
    });
  });
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.type === 'klee-send') {
    (async () => {
      const text = msg.text || '';
      if (!text) { sendResponse({ ok: false, error: '空链接' }); return; }
      let base = await findKlee();
      if (base) {
        try {
          const res = await sendToBase(base, text);
          if (res.ok) { sendResponse({ ok: true }); return; }
        } catch (_) {}
      }
      // KLEE not running -> launch it directly with the link via klee:// protocol
      try {
        const launched = await launchViaProtocol(text);
        sendResponse(launched);
      } catch (_) {
        sendResponse({ ok: false, error: '启动失败，请手动打开 KLEE' });
      }
    })();
    return true;
  }
  return false;
});

chrome.action.onClicked.addListener(async () => {
  const base = await findKlee();
  if (base) {
    chrome.tabs.create({ url: base + '/' });
  } else {
    chrome.tabs.create({ url: 'klee://send', active: true }, (tab) => {
      if (tab && tab.id != null) setTimeout(() => {
        try { chrome.tabs.remove(tab.id, () => void chrome.runtime.lastError); } catch (_) {}
      }, 8000);
    });
  }
});
