/*
 * PressKitLive — Meta Pixel + Çerez Onayı (KVKK)
 * Sunucu bu dosyayı /meta.js adresinden servis ederken __META_PIXEL_ID__ değerini
 * META_PIXEL_ID ortam değişkeninden yazar. Piksel YALNIZCA "Kabul et" sonrası yüklenir.
 */
(function () {
  'use strict';

  var PIXEL_ID = '__META_PIXEL_ID__';
  var CONSENT_KEY = 'pkl_cookie_consent'; // 'granted' | 'denied'
  var pixelLoaded = false;
  var queue = [];

  var T = {
    tr: {
      text: 'Size daha iyi bir deneyim sunmak ve reklam performansını ölçmek için Meta Pixel çerezleri kullanıyoruz. Bu çerezler yalnızca onay vermeniz halinde yüklenir.',
      accept: 'Kabul et',
      reject: 'Reddet',
      more: 'Gizlilik Politikası'
    },
    en: {
      text: 'We use Meta Pixel cookies to improve your experience and measure ad performance. These cookies are only loaded if you give your consent.',
      accept: 'Accept',
      reject: 'Reject',
      more: 'Privacy Policy'
    }
  };

  function lang() {
    var l = 'tr';
    try { l = localStorage.getItem('presskit_lang') || 'tr'; } catch (e) {}
    return l === 'en' ? 'en' : 'tr';
  }

  function getConsent() {
    try { return localStorage.getItem(CONSENT_KEY); } catch (e) { return null; }
  }
  function hasConsent() { return getConsent() === 'granted'; }

  // ---------------- Meta Pixel (yalnızca onay sonrası) ----------------
  function loadPixel() {
    if (pixelLoaded || !PIXEL_ID || PIXEL_ID.indexOf('__META') === 0) return;
    pixelLoaded = true;
    /* eslint-disable */
    !function(f,b,e,v,n,t,s){if(f.fbq)return;n=f.fbq=function(){n.callMethod?
    n.callMethod.apply(n,arguments):n.queue.push(arguments)};if(!f._fbq)f._fbq=n;
    n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;
    t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}(window,
    document,'script','https://connect.facebook.net/en_US/fbevents.js');
    /* eslint-enable */
    window.fbq('init', PIXEL_ID);
    window.fbq('track', 'PageView');
    var pending = queue.splice(0, queue.length);
    pending.forEach(function (q) { fire(q.name, q.data, q.eventId); });
  }

  function fire(name, data, eventId) {
    if (!window.fbq) return;
    var opts = eventId ? { eventID: String(eventId) } : undefined;
    if (opts) window.fbq('track', name, data || {}, opts);
    else window.fbq('track', name, data || {});
  }

  /** Olay gönder: onay yoksa gönderilmez; onay sonradan gelirse kuyruktan gönderilir. */
  function track(name, data, eventId) {
    var c = getConsent();
    if (c === 'denied') return;
    if (c === 'granted' && pixelLoaded) { fire(name, data, eventId); return; }
    if (queue.length < 20) queue.push({ name: name, data: data, eventId: eventId });
    if (c === 'granted') loadPixel();
  }

  function readCookie(n) {
    var m = document.cookie.match(new RegExp('(?:^|; )' + n + '=([^;]*)'));
    return m ? decodeURIComponent(m[1]) : '';
  }

  /** Sunucuya (CAPI eşleştirme için) gönderilecek bağlam. Onay yoksa hiçbir tanımlayıcı gitmez. */
  function clientContext() {
    if (!hasConsent()) return { metaConsent: false };
    var fbc = readCookie('_fbc');
    if (!fbc) {
      var m = location.search.match(/[?&]fbclid=([^&]+)/);
      if (m) fbc = 'fb.1.' + Date.now() + '.' + m[1];
    }
    return {
      metaConsent: true,
      fbp: readCookie('_fbp'),
      fbc: fbc,
      sourceUrl: location.href.split('#')[0]
    };
  }

  // ---------------- Çerez bandı ----------------
  function injectStyle() {
    if (document.getElementById('pkl-consent-style')) return;
    var s = document.createElement('style');
    s.id = 'pkl-consent-style';
    s.textContent =
      '#pklConsentBar{position:fixed;left:16px;right:16px;bottom:16px;z-index:2147483000;max-width:880px;margin:0 auto;' +
      'display:flex;align-items:center;gap:16px;flex-wrap:wrap;padding:16px 20px;border-radius:16px;' +
      'background:rgba(18,18,20,.92);backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);' +
      'border:1px solid rgba(29,185,84,.35);box-shadow:0 16px 48px rgba(0,0,0,.6);color:#d4d4d8;' +
      'font:400 13px/1.55 Inter,system-ui,sans-serif;animation:pklConsentIn .35s ease}' +
      '@keyframes pklConsentIn{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:none}}' +
      '#pklConsentBar p{flex:1 1 320px;margin:0}' +
      '#pklConsentBar a{color:#1db954;text-decoration:underline;font-weight:600}' +
      '#pklConsentBar .pkl-btns{display:flex;gap:10px;flex-shrink:0}' +
      '#pklConsentBar button{cursor:pointer;border-radius:10px;padding:9px 18px;font:800 13px Inter,system-ui,sans-serif;' +
      'border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.06);color:#fff;transition:transform .15s}' +
      '#pklConsentBar button:hover{transform:translateY(-1px)}' +
      '#pklConsentBar button.pkl-accept{background:#1db954;border-color:#1db954;color:#06130b}';
    document.head.appendChild(s);
  }

  function renderBar() {
    var bar = document.getElementById('pklConsentBar');
    if (getConsent()) { if (bar) bar.remove(); return; }
    if (!document.body) return;
    injectStyle();
    var t = T[lang()];
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'pklConsentBar';
      bar.setAttribute('role', 'dialog');
      bar.setAttribute('aria-live', 'polite');
      document.body.appendChild(bar);
    }
    bar.innerHTML =
      '<p>' + t.text + ' <a href="/gizlilik-politikasi.html">' + t.more + '</a></p>' +
      '<div class="pkl-btns">' +
      '<button type="button" id="pklConsentReject">' + t.reject + '</button>' +
      '<button type="button" id="pklConsentAccept" class="pkl-accept">' + t.accept + '</button>' +
      '</div>';
    document.getElementById('pklConsentAccept').onclick = function () { setConsent('granted'); };
    document.getElementById('pklConsentReject').onclick = function () { setConsent('denied'); };
  }

  function setConsent(v) {
    try { localStorage.setItem(CONSENT_KEY, v); } catch (e) {}
    var bar = document.getElementById('pklConsentBar');
    if (bar) bar.remove();
    if (v === 'granted') {
      loadPixel();
    } else {
      queue.length = 0;
      if (window.fbq) { try { window.fbq('consent', 'revoke'); } catch (e) {} }
      ['_fbp', '_fbc'].forEach(function (c) {
        document.cookie = c + '=; Max-Age=0; path=/';
        document.cookie = c + '=; Max-Age=0; path=/; domain=.' + location.hostname.replace(/^www\./, '');
      });
    }
  }

  /** Çerez tercihini yeniden aç (gizlilik sayfasındaki bağlantı). */
  function reopen() {
    try { localStorage.removeItem(CONSENT_KEY); } catch (e) {}
    renderBar();
  }

  // ---------------- Dil: yasal sayfalardaki TR/EN blokları ----------------
  function applyLangBlocks() {
    var l = lang();
    var nodes = document.querySelectorAll('[data-meta-lang]');
    for (var i = 0; i < nodes.length; i++) {
      nodes[i].style.display = nodes[i].getAttribute('data-meta-lang') === l ? '' : 'none';
    }
  }

  // ---------------- Olaylar ----------------
  function setupViewContent() {
    var el = document.getElementById('fiyatlandirma');
    if (!el || !('IntersectionObserver' in window)) return;
    var done = false;
    try { done = sessionStorage.getItem('pkl_vc_pricing') === '1'; } catch (e) {}
    if (done) return;
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) {
          io.disconnect();
          try { sessionStorage.setItem('pkl_vc_pricing', '1'); } catch (e) {}
          track('ViewContent', { content_name: 'Fiyatlandırma' });
        }
      });
    }, { threshold: 0.25 });
    io.observe(el);
  }

  document.addEventListener('click', function (e) {
    var el = e.target && e.target.closest ? e.target.closest('[data-meta-event]') : null;
    if (!el) return;
    var kind = el.getAttribute('data-meta-event');
    if (kind === 'contact-quote') track('Contact', { content_name: 'Kurumsal Teklif' });
    else if (kind === 'contact-whatsapp') track('Contact', { content_name: 'WhatsApp' });
  }, true);

  window.addEventListener('languageChanged', function () { renderBar(); applyLangBlocks(); });

  function init() {
    if (hasConsent()) loadPixel();
    renderBar();
    applyLangBlocks();
    setupViewContent();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

  window.PKLMeta = {
    track: track,
    hasConsent: hasConsent,
    clientContext: clientContext,
    reopen: reopen
  };
})();
