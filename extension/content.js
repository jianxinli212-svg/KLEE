// KLEE link sniffer: detects pan.quark.cn share links on any page and offers one-click send
(() => {
  if (window.__kleeSnifferLoaded) return;
  window.__kleeSnifferLoaded = true;

  const RE = /https?:\/\/(?:pan\.quark\.cn|drive\.uc\.cn|fast\.uc\.cn)\/s\/[0-9a-zA-Z]+(?:\?[^\s"'<>]*)?/g;
  const seen = new Set();
  let card = null;
  let currentUrl = '';
  let hideTimer = null;

  function extract(text) {
    if (!text) return null;
    const m = String(text).match(RE);
    return m ? m[0] : null;
  }

  function hideCard() {
    if (card) card.classList.remove('show');
  }

  function showCard(url) {
    if (!url || url === currentUrl) return;
    currentUrl = url;
    if (!card) {
      card = document.createElement('div');
      card.id = 'klee-sniff-card';
      card.innerHTML =
        '<div class="klee-sniff-head">' +
          '<img class="klee-sniff-ico" src="' + chrome.runtime.getURL('icon.png') + '" alt="KLEE">' +
          '<span class="klee-sniff-title">KLEE · 检测到网盘分享链接</span>' +
          '<button class="klee-sniff-close" title="关闭">×</button>' +
        '</div>' +
        '<div class="klee-sniff-url"></div>' +
        '<div class="klee-sniff-row">' +
          '<button class="klee-sniff-btn">用 KLEE 下载</button>' +
          '<span class="klee-sniff-msg"></span>' +
        '</div>';
      document.documentElement.appendChild(card);
      card.querySelector('.klee-sniff-close').addEventListener('click', hideCard);
      card.querySelector('.klee-sniff-btn').addEventListener('click', () => {
        const btn = card.querySelector('.klee-sniff-btn');
        const msg = card.querySelector('.klee-sniff-msg');
        btn.disabled = true;
        msg.textContent = '发送中…';
        msg.className = 'klee-sniff-msg';
        try {
          chrome.runtime.sendMessage({ type: 'klee-send', text: currentUrl }, (res) => {
            btn.disabled = false;
            if (res && res.ok && res.launched) {
              msg.textContent = '正在启动 KLEE…（若浏览器询问请点允许）';
              msg.className = 'klee-sniff-msg ok';
              setTimeout(hideCard, 3800);
            } else if (res && res.ok) {
              msg.textContent = '已发送到 KLEE';
              msg.className = 'klee-sniff-msg ok';
              setTimeout(hideCard, 1600);
            } else {
              msg.textContent = (res && res.error) ? res.error : '启动失败，请手动打开 KLEE';
              msg.className = 'klee-sniff-msg err';
            }
          });
        } catch (e) {
          btn.disabled = false;
          msg.textContent = '扩展已失效，请刷新页面';
          msg.className = 'klee-sniff-msg err';
        }
      });
    }
    card.querySelector('.klee-sniff-url').textContent = url;
    const msg = card.querySelector('.klee-sniff-msg');
    msg.textContent = '';
    msg.className = 'klee-sniff-msg';
    card.querySelector('.klee-sniff-btn').disabled = false;
    card.classList.add('show');
    clearTimeout(hideTimer);
    hideTimer = setTimeout(hideCard, 15000);
  }

  function scan(text) {
    const u = extract(text);
    if (u && !seen.has(u)) {
      seen.add(u);
      showCard(u);
    }
  }

  function scanDocument() {
    try {
      document.querySelectorAll('a[href*="pan.quark.cn/s/"], a[href*="drive.uc.cn/s/"], a[href*="fast.uc.cn/s/"]').forEach((a) => scan(a.href));
      const bodyText = document.body ? document.body.innerText : '';
      if (bodyText) {
        const m = bodyText.match(RE);
        if (m) m.forEach((u) => scan(u));
      }
    } catch (_) {}
  }

  document.addEventListener('paste', (e) => {
    try {
      const t = (e.clipboardData || window.clipboardData).getData('text');
      scan(t);
    } catch (_) {}
  }, true);

  document.addEventListener('mouseup', () => {
    const sel = String(window.getSelection());
    if (sel && sel.length < 500) scan(sel);
  }, true);

  setTimeout(scanDocument, 800);
  setTimeout(scanDocument, 3000);
  try {
    const mo = new MutationObserver(() => {
      clearTimeout(window.__kleeMo);
      window.__kleeMo = setTimeout(scanDocument, 1500);
    });
    mo.observe(document.documentElement, { childList: true, subtree: true });
  } catch (_) {}
})();
