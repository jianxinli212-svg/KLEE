// KLEE extension service worker: relays detected links to the local KLEE API
const KLEE = 'http://127.0.0.1:17890';

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.type === 'klee-send') {
    fetch(KLEE + '/api/quick', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: msg.text }),
    })
      .then((r) => r.json().then((j) => sendResponse(Object.assign({ ok: r.ok }, j))))
      .catch(() => sendResponse({ ok: false, error: 'KLEE 未运行' }));
    return true;
  }
  return false;
});

chrome.action.onClicked.addListener(() => {
  chrome.tabs.create({ url: KLEE + '/' });
});
