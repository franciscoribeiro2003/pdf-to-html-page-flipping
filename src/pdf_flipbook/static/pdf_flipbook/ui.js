/* django-pdf-flipbook management UI: upload with progress, status polling, copy link, confirm. */
(function () {
  'use strict';

  function $(sel, root) { return (root || document).querySelector(sel); }

  // ---------- upload ----------
  var form = $('#uploadForm');
  if (form) {
    var input = $('#id_pdf', form), drop = $('#dropZone', form), label = $('#dropLabel', form);
    var title = $('#id_title', form), errBox = $('#uploadError', form), prog = $('#uploadProgress', form);
    var btn = $('#uploadBtn', form), defaultLabel = label.textContent;

    function showFile() {
      var f = input.files && input.files[0];
      drop.classList.toggle('has-file', !!f);
      label.textContent = f ? f.name + ' · ' + (f.size / 1048576).toFixed(1) + ' MB' : defaultLabel;
    }
    input.addEventListener('change', showFile);
    ['dragenter', 'dragover'].forEach(function (ev) { drop.addEventListener(ev, function () { drop.classList.add('is-over'); }); });
    ['dragleave', 'drop'].forEach(function (ev) { drop.addEventListener(ev, function () { drop.classList.remove('is-over'); }); });

    form.addEventListener('submit', function (e) {
      if (!window.FormData || !window.XMLHttpRequest) return; // plain form post
      e.preventDefault();
      errBox.hidden = true;
      if (!input.files || !input.files[0]) { errBox.textContent = drop.querySelector('strong').textContent; errBox.hidden = false; return; }
      var xhr = new XMLHttpRequest();
      xhr.open('POST', form.action || location.href);
      xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
      var bar = $('.pfb-progress-bar span', prog), pct = $('.pfb-progress-text b', prog);
      prog.hidden = false; btn.disabled = true; title.disabled = false;
      xhr.upload.onprogress = function (ev) {
        if (!ev.lengthComputable) return;
        var p = Math.round(ev.loaded * 100 / ev.total);
        bar.style.width = p + '%'; pct.textContent = p + '%';
      };
      xhr.onload = function () {
        var data = null;
        try { data = JSON.parse(xhr.responseText); } catch (err) { /* not json */ }
        if (xhr.status === 200 && data && data.ok) { location.href = data.url; return; }
        btn.disabled = false; prog.hidden = true;
        var msgs = [];
        if (data && data.errors) Object.keys(data.errors).forEach(function (k) { data.errors[k].forEach(function (m) { msgs.push(m.message); }); });
        errBox.textContent = msgs.join(' ') || ('Error ' + xhr.status);
        errBox.hidden = false;
      };
      xhr.onerror = function () { btn.disabled = false; prog.hidden = true; errBox.textContent = 'Network error'; errBox.hidden = false; };
      xhr.send(new FormData(form));
    });
  }

  // ---------- status polling (detail page) ----------
  var card = $('#statusCard');
  if (card && card.dataset.running === '1') {
    var url = card.dataset.statusUrl;
    var tick = function () {
      fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' }, credentials: 'same-origin' })
        .then(function (r) { return r.json(); })
        .then(function (s) {
          var bar = $('[data-role=progress] .pfb-progress-bar span', card), pct = $('[data-role=progress] b', card);
          bar.style.width = s.progress + '%'; pct.textContent = s.progress + '%';
          var pill = $('[data-role=pill]', card);
          pill.textContent = s.status_label; pill.className = 'pfb-pill pfb-pill-' + s.status;
          if (s.running) { setTimeout(tick, 1000); return; }
          location.reload(); // done or failed: render final state server-side
        })
        .catch(function () { setTimeout(tick, 3000); });
    };
    setTimeout(tick, 800);
  }

  // ---------- list: refresh running items ----------
  var running = document.querySelectorAll('.pfb-item[data-status-url]:not([data-status-url=""])');
  if (running.length) {
    var pollList = function () {
      var pending = 0;
      Promise.all(Array.prototype.map.call(running, function (li) {
        return fetch(li.dataset.statusUrl, { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (s) {
          var pill = $('[data-role=pill]', li);
          pill.textContent = s.status_label + (s.status === 'processing' ? ' ' + s.progress + '%' : '');
          pill.className = 'pfb-pill pfb-pill-' + s.status;
          if (s.running) pending++; else li.dataset.finished = '1';
        });
      })).then(function () {
        if (pending) setTimeout(pollList, 1500);
        else location.reload();
      }, function () { setTimeout(pollList, 4000); });
    };
    setTimeout(pollList, 1500);
  }

  // ---------- copy public link ----------
  var copy = $('[data-role=copy]');
  if (copy) {
    copy.addEventListener('click', function () {
      var text = ($('[data-role=url]') || {}).textContent || '';
      var original = copy.textContent;
      var done = function () { copy.textContent = copy.dataset.done; setTimeout(function () { copy.textContent = original; }, 2000); };
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text.trim()).then(done);
      else { var ta = document.createElement('textarea'); ta.value = text.trim(); document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); done(); } catch (e) { /* ignore */ } ta.remove(); }
    });
  }

  // ---------- confirm destructive forms ----------
  document.querySelectorAll('form[data-confirm]').forEach(function (f) {
    f.addEventListener('submit', function (e) { if (!window.confirm(f.dataset.confirm)) e.preventDefault(); });
  });
})();
