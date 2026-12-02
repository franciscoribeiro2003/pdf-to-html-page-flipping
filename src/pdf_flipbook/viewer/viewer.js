/* django-pdf-flipbook viewer. Config comes from window.FLIPBOOK (see converter.render_viewer_html). */
(function () {
  'use strict';
  var C = window.FLIPBOOK || {};
  var N = C.pages || 1, W = C.width || 1400, H = C.height || 1767;

  var STR = {
    pt: {
      thumbs: 'Mostrar/ocultar miniaturas', download: 'Descarregar PDF', share: 'Partilhar', fullscreen: 'Ecrã inteiro',
      prev: 'Anterior', next: 'Seguinte', page: 'Página', search: 'Pesquisar', up: 'Mover para cima', down: 'Mover para baixo',
      left: 'Mover para a esquerda', right: 'Mover para a direita', thumbsPrev: 'Miniaturas anteriores',
      thumbsNext: 'Miniaturas seguintes', close: 'Fechar', copyHeading: 'Copiar link da publicação', copy: 'Copiar link',
      copied: 'Copiado ✓', startHere: 'Começar na página atual', socialHeading: 'Partilhar nas redes sociais',
      socialText: 'Clique numa das opções para partilhar esta publicação.', noResults: 'Sem resultados',
      searchUnavailable: 'Pesquisa indisponível', result: 'Página {p} — resultado {i} de {n}', nextHint: ' (Enter para o seguinte)'
    },
    en: {
      thumbs: 'Show/hide thumbnails', download: 'Download PDF', share: 'Share', fullscreen: 'Full screen',
      prev: 'Previous', next: 'Next', page: 'Page', search: 'Search', up: 'Move up', down: 'Move down',
      left: 'Move left', right: 'Move right', thumbsPrev: 'Previous thumbnails', thumbsNext: 'Next thumbnails',
      close: 'Close', copyHeading: 'Copy link to publication', copy: 'Copy link', copied: 'Copied ✓',
      startHere: 'Start on current page', socialHeading: 'Share on social networks',
      socialText: 'Click one of the options to share this publication.', noResults: 'No results',
      searchUnavailable: 'Search unavailable', result: 'Page {p} — result {i} of {n}', nextHint: ' (Enter for next)'
    }
  };
  var T = STR[(C.lang || 'pt').slice(0, 2)] || STR.pt;
  function t(k) { return T[k] || STR.pt[k] || k; }

  function $(id) { return document.getElementById(id); }
  function pad(n) { return ('00' + n).slice(-3); }
  function pageSrc(p) { return 'docs/p-' + pad(p) + '.jpg'; }
  function thumbSrc(p) { return 'docs/t-' + pad(p) + '.jpg'; }

  // static labels
  document.querySelectorAll('[data-t]').forEach(function (el) { el.textContent = t(el.getAttribute('data-t')); });
  document.querySelectorAll('[data-tt]').forEach(function (el) {
    var v = t(el.getAttribute('data-tt'));
    el.setAttribute('title', v); el.setAttribute('aria-label', v);
  });
  $('pageTotal').textContent = '/ ' + N;
  if (C.pdf) $('dlBtn').href = C.pdf;

  var stage = $('stage'), wrap = $('bookWrap');
  var flip = null, current = 0, zoom = 1, portrait = false;

  // spreads: [1], [2,3], [4,5] ... (last page alone when N is even)
  var spreads = [[1]], i;
  for (i = 2; i < N; i += 2) spreads.push([i, i + 1]);
  if (N > 1 && N % 2 === 0) spreads.push([N]);
  function spreadOf(idx) { var p = idx + 1; for (var k = 0; k < spreads.length; k++) if (spreads[k].indexOf(p) >= 0) return k; return 0; }

  function fitSize() {
    var cs = getComputedStyle(stage);
    var aw = stage.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    var ah = stage.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
    portrait = N === 1 || aw < 640 || aw / ah < (W / H) * 1.25;
    var cols = portrait ? 1 : 2, h = ah, w = h * W / H;
    if (w * cols > aw) { w = aw / cols; h = w * H / W; }
    return { w: Math.floor(w * zoom), h: Math.floor(h * zoom), cols: cols };
  }

  // which point of the book is at the centre of the screen (0..1)
  function viewCenter() {
    var wr = wrap.getBoundingClientRect(), sr = stage.getBoundingClientRect();
    if (!wr.width) return { x: .5, y: .5 };
    return { x: (sr.left + stage.clientWidth / 2 - wr.left) / wr.width, y: (sr.top + stage.clientHeight / 2 - wr.top) / wr.height };
  }
  function centerOn(fx, fy) {
    var wr = wrap.getBoundingClientRect(), sr = stage.getBoundingClientRect();
    stage.scrollLeft += (wr.left + fx * wr.width) - (sr.left + stage.clientWidth / 2);
    stage.scrollTop += (wr.top + fy * wr.height) - (sr.top + stage.clientHeight / 2);
  }

  function build(startAt) {
    var c = viewCenter();
    var s = fitSize();
    if (s.w < 10 || s.h < 10) return;
    stage.classList.toggle('zoomed', zoom > 1);
    if (flip) { try { flip.destroy(); } catch (e) { /* already gone */ } }
    wrap.innerHTML = '';
    var bookEl = document.createElement('div'); wrap.appendChild(bookEl);
    wrap.style.width = (s.w * s.cols) + 'px'; wrap.style.height = s.h + 'px';
    for (var k = 0; k < N; k++) {
      var p = document.createElement('div'); p.className = 'page';
      var img = document.createElement('img');
      img.alt = t('page') + ' ' + (k + 1);
      if (Math.abs(k - (startAt || 0)) > 3) img.loading = 'lazy';
      img.src = pageSrc(k + 1);
      p.appendChild(img); bookEl.appendChild(p);
    }
    flip = new St.PageFlip(bookEl, {
      width: s.w, height: s.h, size: 'fixed', showCover: true, usePortrait: portrait, autoSize: false,
      maxShadowOpacity: 0.45, mobileScrollSupport: false, flippingTime: 700, startPage: startAt || 0,
      useMouseEvents: zoom === 1
    });
    flip.loadFromHTML(bookEl.querySelectorAll('.page'));
    flip.on('flip', function (e) { current = e.data; update(); });
    flip.on('init', function () { current = flip.getCurrentPageIndex(); update(); });
    if (zoom > 1) centerOn(c.x, c.y);
    navRender();
  }

  function visible() { return portrait ? [current + 1] : spreads[spreadOf(current)]; }

  function goTo(p) {
    p = Math.max(1, Math.min(N, p | 0));
    if (!flip || visible().indexOf(p) >= 0) return;
    var dist = Math.abs(spreadOf(p - 1) - spreadOf(current));
    if (dist === 1 && zoom === 1) flip.flip(p - 1); else flip.turnToPage(p - 1);
    current = p - 1; update();
  }

  function update() {
    var v = visible();
    $('pageBox').value = v.join('-');
    $('prevSide').disabled = current <= 0;
    $('nextSide').disabled = v[v.length - 1] >= N;
    var cur = spreadOf(current), tb = th.children;
    for (var k = 0; k < tb.length; k++) tb[k].classList.toggle('cur', k === cur);
    var el = tb[cur];
    if (el) th.scrollLeft = el.offsetLeft - th.offsetLeft - (th.clientWidth - el.offsetWidth) / 2;
    if (history.replaceState) history.replaceState(null, '', '#page=' + v[0]);
    stripArrows();
    navRender();
  }

  // ---- pan by dragging when zoomed ----
  var drag = null;
  stage.addEventListener('pointerdown', function (e) {
    if (zoom <= 1 || e.pointerType === 'touch' || e.button !== 0) return;
    drag = { x: e.clientX, y: e.clientY, sl: stage.scrollLeft, st: stage.scrollTop, moved: false };
    stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener('pointermove', function (e) {
    if (!drag) return;
    var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.moved && Math.abs(dx) + Math.abs(dy) > 3) { drag.moved = true; stage.classList.add('dragging'); }
    stage.scrollLeft = drag.sl - dx; stage.scrollTop = drag.st - dy;
  });
  function endDrag() { drag = null; stage.classList.remove('dragging'); }
  stage.addEventListener('pointerup', endDrag);
  stage.addEventListener('pointercancel', endDrag);
  stage.addEventListener('scroll', navView);
  stage.addEventListener('wheel', function (e) {     // ctrl/cmd + wheel or trackpad pinch
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault();
    setZoom(zoom * (e.deltaY < 0 ? 1.1 : 1 / 1.1));
  }, { passive: false });
  stage.addEventListener('dblclick', function () { setZoom(zoom > 1 ? 1 : 2); });

  // ---- zoom navigator ----
  var nav = $('nav'), navMap = $('navMap'), navV = $('navView'), NAVW = 180;
  function navRender() {
    nav.classList.toggle('show', zoom > 1);
    if (zoom <= 1) return;
    var cols = portrait ? 1 : 2, sw = NAVW / cols, sh = Math.round(sw * H / W), slots;
    if (portrait) slots = [current + 1];
    else { var v = visible(); slots = v.length === 2 ? v : (v[0] === 1 ? [0, 1] : [v[0], 0]); }
    navMap.querySelectorAll('.slot').forEach(function (n) { n.remove(); });
    slots.forEach(function (p) {
      var d = document.createElement('div'); d.className = 'slot';
      d.style.width = sw + 'px'; d.style.height = sh + 'px';
      if (p) { var im = document.createElement('img'); im.alt = ''; im.src = thumbSrc(p); d.appendChild(im); }
      navMap.insertBefore(d, navV);
    });
    navView();
  }
  function navView() {
    if (zoom <= 1) return;
    var wr = wrap.getBoundingClientRect(), sr = stage.getBoundingClientRect();
    var mw = navMap.clientWidth, mh = navMap.clientHeight;
    var x0 = Math.max(0, (sr.left - wr.left) / wr.width), y0 = Math.max(0, (sr.top - wr.top) / wr.height);
    var x1 = Math.min(1, (sr.right - wr.left) / wr.width), y1 = Math.min(1, (sr.bottom - wr.top) / wr.height);
    navV.style.left = x0 * mw + 'px'; navV.style.top = y0 * mh + 'px';
    navV.style.width = Math.max(6, (x1 - x0) * mw) + 'px'; navV.style.height = Math.max(6, (y1 - y0) * mh) + 'px';
  }
  function navMove(e) {
    var r = navMap.getBoundingClientRect();
    centerOn(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)));
  }
  var navDrag = false;
  navMap.addEventListener('pointerdown', function (e) { navDrag = true; navMap.setPointerCapture(e.pointerId); navMove(e); e.preventDefault(); });
  navMap.addEventListener('pointermove', function (e) { if (navDrag) navMove(e); });
  navMap.addEventListener('pointerup', function () { navDrag = false; });
  navMap.addEventListener('pointercancel', function () { navDrag = false; });
  function nudge(dx, dy) { stage.scrollBy({ left: dx * stage.clientWidth * .25, top: dy * stage.clientHeight * .25, behavior: 'smooth' }); }
  $('navUp').onclick = function () { nudge(0, -1); };
  $('navDown').onclick = function () { nudge(0, 1); };
  $('navLeft').onclick = function () { nudge(-1, 0); };
  $('navRight').onclick = function () { nudge(1, 0); };

  // ---- bottom strip ----
  var th = $('thumbs');
  spreads.forEach(function (sp) {
    var b = document.createElement('button');
    b.title = t('page') + ' ' + sp.join('-');
    sp.forEach(function (p) {
      var im = document.createElement('img');
      im.loading = 'lazy'; im.alt = t('page') + ' ' + p;
      im.style.aspectRatio = W + ' / ' + H;  // reserve width before the image loads
      im.src = thumbSrc(p); b.appendChild(im);
    });
    b.onclick = function () { goTo(sp[0]); };
    th.appendChild(b);
  });
  function stripArrows() {
    $('stripPrev').disabled = th.scrollLeft <= 2;
    $('stripNext').disabled = th.scrollLeft + th.clientWidth >= th.scrollWidth - 2;
  }
  th.addEventListener('scroll', stripArrows);
  $('stripPrev').onclick = function () { th.scrollLeft -= th.clientWidth * 0.8; };
  $('stripNext').onclick = function () { th.scrollLeft += th.clientWidth * 0.8; };

  // ---- toolbar ----
  function toast(msg) { var el = $('toast'); el.textContent = msg; el.classList.add('show'); clearTimeout(el._h); el._h = setTimeout(function () { el.classList.remove('show'); }, 2200); }
  $('listBtn').onclick = function () {
    var hidden = $('strip').classList.toggle('hidden');
    this.setAttribute('aria-pressed', String(!hidden));
    setTimeout(function () { build(current); }, 220);
  };
  var zt;
  function setZoom(z) {
    z = Math.round(Math.min(3, Math.max(1, z)) * 10) / 10;
    if (z === zoom) return;
    zoom = z; $('zoomRange').value = z;
    clearTimeout(zt); zt = setTimeout(function () { build(current); }, 120);
  }
  $('zoomRange').oninput = function () { setZoom(parseFloat(this.value)); };
  $('fsBtn').onclick = function () {
    var d = document, el = d.documentElement;
    if (d.fullscreenElement || d.webkitFullscreenElement) (d.exitFullscreen || d.webkitExitFullscreen).call(d);
    else if (el.requestFullscreen || el.webkitRequestFullscreen) (el.requestFullscreen || el.webkitRequestFullscreen).call(el);
  };
  function prev() { var v = visible(); if (v[0] > 1) { if (zoom === 1) flip.flipPrev(); else goTo(v[0] - 1); } }
  function next() { var v = visible(); if (v[v.length - 1] < N) { if (zoom === 1) flip.flipNext(); else goTo(v[v.length - 1] + 1); } }
  $('prevBtn').onclick = $('prevSide').onclick = prev;
  $('nextBtn').onclick = $('nextSide').onclick = next;
  var pageBox = $('pageBox');
  pageBox.addEventListener('keydown', function (e) { if (e.key === 'Enter') { goTo(parseInt(this.value, 10) || 1); this.blur(); } });
  pageBox.addEventListener('focus', function () { this.select(); });
  pageBox.addEventListener('blur', function () { this.value = visible().join('-'); });

  // ---- share panel ----
  function shareLink() {
    var base = location.href.split('#')[0];
    return $('shareAtPage').checked ? base + '#page=' + visible()[0] : base;
  }
  function shareRefresh() {
    var u = shareLink(), e = encodeURIComponent(u), ti = encodeURIComponent(document.title);
    $('shareUrl').value = u;
    var links = {
      linkedin: 'https://www.linkedin.com/sharing/share-offsite/?url=' + e,
      facebook: 'https://www.facebook.com/sharer/sharer.php?u=' + e,
      x: 'https://twitter.com/intent/tweet?url=' + e + '&text=' + ti,
      whatsapp: 'https://wa.me/?text=' + ti + '%20' + e,
      email: 'mailto:?subject=' + ti + '&body=' + e
    };
    document.querySelectorAll('.social a').forEach(function (a) { a.href = links[a.getAttribute('data-net')]; });
  }
  function shareClose() { $('shareBg').classList.remove('open'); }
  $('shareBtn').onclick = function () { $('copyBtn').textContent = t('copy'); shareRefresh(); $('shareBg').classList.add('open'); };
  $('shareAtPage').onchange = shareRefresh;
  $('shareClose').onclick = shareClose;
  $('shareBg').addEventListener('click', function (e) { if (e.target === this) shareClose(); });
  $('shareUrl').addEventListener('focus', function () { this.select(); });
  $('copyBtn').onclick = function () {
    var inp = $('shareUrl'), btn = this;
    function done() { btn.textContent = t('copied'); setTimeout(function () { btn.textContent = t('copy'); }, 2000); }
    function fallback() { inp.focus(); inp.select(); try { document.execCommand('copy'); done(); } catch (e) { /* ignore */ } }
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(inp.value).then(done, fallback);
    else fallback();
  };

  // ---- search (text extracted from the PDF) ----
  var texts = null, lastQ = '', hits = [], hitPos = -1;
  function norm(s) { return s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, ''); }
  if (C.search) fetch(C.search).then(function (r) { return r.json(); }).then(function (j) { texts = j.map(norm); }).catch(function () {});
  function search() {
    var q = norm($('searchBox').value.trim());
    if (!q) { $('searchBox').focus(); return; }
    if (!texts) { toast(t('searchUnavailable')); return; }
    if (q !== lastQ) { lastQ = q; hits = []; texts.forEach(function (tx, k) { if (tx.indexOf(q) >= 0) hits.push(k + 1); }); hitPos = -1; }
    if (!hits.length) { toast(t('noResults')); return; }
    hitPos = (hitPos + 1) % hits.length;
    goTo(hits[hitPos]);
    toast(t('result').replace('{p}', hits[hitPos]).replace('{i}', hitPos + 1).replace('{n}', hits.length) + (hits.length > 1 ? t('nextHint') : ''));
  }
  $('searchBtn').onclick = search;
  $('searchBox').addEventListener('keydown', function (e) { if (e.key === 'Enter') search(); });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { shareClose(); return; }
    if (e.target.tagName === 'INPUT' || $('shareBg').classList.contains('open')) return;
    if (e.key === 'ArrowLeft') prev();
    else if (e.key === 'ArrowRight') next();
    else if (e.key === 'Home') goTo(1);
    else if (e.key === 'End') goTo(N);
  });

  var rt;
  window.addEventListener('resize', function () { clearTimeout(rt); rt = setTimeout(function () { build(current); }, 200); });

  var start = parseInt((location.hash.match(/page=(\d+)/) || [])[1], 10);
  build(start > 0 && start <= N ? start - 1 : 0);
})();
