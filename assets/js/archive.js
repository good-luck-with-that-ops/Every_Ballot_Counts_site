// Puts an "archived" link beside every source that has a dated copy in the Wayback Machine (assets/data/archive.json).
(function () {
  var main = document.getElementById('main'); if (!main || !window.fetch || !window.EBC_ARCHIVE) return;
  fetch(window.EBC_ARCHIVE).then(function (r) { return r.ok ? r.json() : null; }).then(function (db) {
    var copies = db && db.copies; if (!copies || !Object.keys(copies).length) return;
    function add(a) {
      if (a.dataset.arch || a.classList.contains('arch') || a.classList.contains('btn') || a.closest('nav,svg,h1,h2,h3')) return;
      var c = copies[(a.getAttribute('href') || '').split('#')[0]]; if (!c) return;
      a.dataset.arch = '1';
      var l = document.createElement('a'); l.className = 'arch'; l.href = c.u; l.rel = 'noopener'; l.textContent = 'archived';
      l.title = 'Copy saved ' + c.d; l.setAttribute('aria-label', 'Archived copy of ' + a.textContent.trim() + ', saved ' + c.d);
      a.insertAdjacentElement('afterend', l); a.insertAdjacentText('afterend', ' ');
    }
    function scan(n) { if (n.nodeType !== 1) return; if (n.matches('a[href^="http"]')) add(n); n.querySelectorAll('a[href^="http"]').forEach(add); }
    scan(main);
    new MutationObserver(function (ms) { ms.forEach(function (m) { m.addedNodes.forEach(scan); }); }).observe(main, { childList: true, subtree: true });
  }).catch(function () {});
})();
