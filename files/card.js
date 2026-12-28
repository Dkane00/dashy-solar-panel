/* Dashy solar card. Data: N0NBH (hamqsl.com). Photos: NASA SDO.
   MUF: Millstone Hill ionosonde (GIRO) through prop.kc2g.com.
   LUF: our own estimate for 100-watt SSB voice (luf.py), not a measurement.
   Reads solar.json, which fetch_solar.py refreshes every hour. */
(function () {
  var root = document.getElementById('odin-solar');
  if (!root) return;
  if (!document.getElementById('odin-solar-css')) {
    var sheet = document.createElement('link');
    sheet.id = 'odin-solar-css'; sheet.rel = 'stylesheet'; sheet.href = '/solar/card.css';
    document.head.appendChild(sheet);
  }
  /* Dark text means a light theme, which needs the darker set of colors */
  function shade() {
    var rgb = (getComputedStyle(root).color.match(/[\d.]+/g) || [255, 255, 255]).map(Number);
    root.classList.toggle('os-light', rgb[0] * .3 + rgb[1] * .59 + rgb[2] * .11 < 128);
  }
  if (window.odinSolarTheme) window.odinSolarTheme.disconnect();
  window.odinSolarTheme = new MutationObserver(function () { setTimeout(shade, 400); });
  window.odinSolarTheme.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'style'] });
  var ORIGINAL = 'https://www.hamqsl.com/solar101vhfpic.php';
  var VIEWS = {
    red: { label: 'Red', code: '0304', tip: 'Active areas and loops at the edge (304)' },
    gold: { label: 'Gold', code: '0193', tip: 'Dark coronal holes, a source of fast solar wind (193)' },
    visible: { label: 'Visible', code: 'HMIIC', tip: 'Sunspots in visible light' }
  };
  var view = 'red';
  try { var saved = localStorage.getItem('odin-solar-view'); if (VIEWS[saved]) view = saved; } catch (e) {}

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    for (var i = 3; i < arguments.length; i++) if (arguments[i]) e.appendChild(arguments[i]);
    return e;
  }
  function link(cls, href, text) {
    var a = el('a', cls, text); a.href = href; a.target = '_blank'; a.rel = 'noopener'; return a;
  }
  function hoursOld(iso) { return (Date.now() - new Date(iso)) / 36e5; }
  function clock(iso) {
    var d = new Date(iso), o = { hour: 'numeric', minute: '2-digit' };
    if (hoursOld(iso) > 20) { o.month = 'short'; o.day = 'numeric'; }
    return d.toLocaleString([], o);
  }
  function age(h) { return h < 48 ? Math.round(h) + ' hours' : Math.round(h / 24) + ' days'; }

  /* Colors: cutoffs are from N0NBH's own table at hamqsl.com/solar2.html.
     Values without a clear published cutoff stay plain on purpose. */
  function level(v, yellow, red) {
    var n = parseFloat(v);
    return isNaN(n) ? '' : n >= red ? 'bad' : n >= yellow ? 'fair' : 'good';
  }
  function xray(v) { return /^[ABC]/.test(v) ? 'good' : /^M/.test(v) ? 'fair' : /^X/.test(v) ? 'bad' : ''; }
  /* Yellow when negative, as in N0NBH's picture; red below -20, as in his table */
  function bz(v) { var n = parseFloat(v); return n < -20 ? 'bad' : n < 0 ? 'fair' : ''; }
  function hf(v) { return { good: 'good', fair: 'fair', poor: 'bad' }[v.toLowerCase()] || ''; }
  function vhf(v) { return /closed/i.test(v) ? 'bad' : /high/i.test(v) ? 'fair' : v ? 'good' : ''; }

  function stat(name, value, cls, unit, tip) {
    if (/^\s*NoRpt\s*$/i.test(value || '')) { value = 'No report'; cls = 'os-none'; unit = ''; }
    var d = el('div', 'os-stat', undefined, el('span', 'os-name', name), el('span', 'os-value ' + (cls || ''), value || 'n/a'));
    if (unit && value) d.lastChild.appendChild(el('small', '', ' ' + unit));
    if (tip) d.title = tip;
    return d;
  }
  function table(heads, rows) {
    var t = el('table', 'os-table'), tr = el('tr');
    heads.forEach(function (h) { var th = el('th', '', h); th.scope = 'col'; tr.appendChild(th); });
    t.appendChild(el('thead', '', undefined, tr));
    var b = t.appendChild(el('tbody'));
    rows.forEach(function (r) {
      var line = el('tr'); line.appendChild(el('td', '', r[0]));
      r.slice(1).forEach(function (c) { line.appendChild(el('td', c[1], c[0] || 'n/a')); });
      b.appendChild(line);
    });
    return t;
  }

  function sun(data) {
    var a = link('os-photo'), img = a.appendChild(el('img')), note = el('div', 'os-note'), bar = el('div', 'os-switch');
    function show() {
      var v = VIEWS[view], posted = (data.photos || {})[view];
      a.href = 'https://sdo.gsfc.nasa.gov/assets/img/latest/latest_2048_' + v.code + '.jpg';
      a.title = v.tip + '. Click for the full-size photo.';
      a.className = 'os-photo os-' + view;
      img.alt = 'The sun now, ' + v.label.toLowerCase() + ' view';
      img.style.visibility = posted ? '' : 'hidden';
      if (posted) img.src = '/solar/' + view + '.jpg?t=' + encodeURIComponent(posted);
      note.textContent = posted ? 'NASA SDO, ' + clock(posted) : 'No new photo for 24 hours';
      note.className = 'os-note' + (!posted || hoursOld(posted) > 6 ? ' fair' : '');
      Array.prototype.forEach.call(bar.children, function (b) { b.setAttribute('aria-pressed', b.dataset.view === view); });
    }
    Object.keys(VIEWS).forEach(function (k) {
      var b = el('button', '', VIEWS[k].label); b.type = 'button'; b.dataset.view = k; b.title = VIEWS[k].tip;
      b.addEventListener('click', function () {
        view = k; try { localStorage.setItem('odin-solar-view', k); } catch (e) {} show();
      });
      bar.appendChild(b);
    });
    show();
    return el('div', 'os-sun', undefined, a, bar, note);
  }

  /* 24-hour HF bar: one block per UTC hour. The MUF grows up from the base line
     and the estimated LUF grows down from it, on the same scale and in the same band colors. */
  var BANDS = [[28, '10m'], [24.89, '12m'], [21, '15m'], [18.068, '17m'], [14, '20m'], [10.1, '30m'], [7, '40m'], [3.5, '80m'], [1.8, '160m']];
  var STEPS = [[0, '80m'], [7, '40\u201330m'], [14, '20\u201317m'], [21, '15\u201312m'], [28, '10m']];
  function band(mhz) { var b = BANDS.find(function (x) { return mhz >= x[0]; }); return b ? 'up to ' + b[1] : 'below 160m'; }
  function step(mhz) { var n = 0; STEPS.forEach(function (s, i) { if (mhz >= s[0]) n = i; }); return n; }
  function mufBar(list, lufList) {
    var H = 36e5, end = Math.floor(Date.now() / H), byHour = {}, slots = [], picked = -1;
    (list || []).forEach(function (r) { byHour[Math.floor(new Date(r.t) / H)] = r; });
    var lufBy = {};
    (lufList || []).forEach(function (r) { lufBy[Math.floor(new Date(r.t) / H)] = r; });
    for (var h = end - 23; h <= end; h++) slots.push({ hour: h, r: byHour[h], l: lufBy[h] });
    var last = slots.slice(-3).reverse().find(function (s) { return s.r; });
    var top = Math.max.apply(null, [35].concat(slots.map(function (s) { return s.r ? s.r.mhz : 0; })));
    var deep = Math.max.apply(null, [15].concat(slots.map(function (s) { return low(s) || 0; })));
    var read = el('span', 'os-muf-read'), bars = el('div', 'os-bars'), axis = el('div', 'os-axis'), key = el('div', 'os-key');
    read.setAttribute('aria-live', 'polite');
    bars.style.setProperty('--down', (deep / top).toFixed(3));
    /* LUF in MHz; 30 when voice would not get through at any HF frequency; undefined when unknown */
    function low(s) { return s.l ? (s.l.mhz === null ? 30 : s.l.mhz) : undefined; }
    function unsure(r) { return !(r.cs >= 50); }
    function utc(s) { return ('0' + new Date(s.hour * H).getUTCHours()).slice(-2); }
    function say(when, s) {
      var r = s && s.r, l = s && low(s), parts = [document.createTextNode(when + ': MUF '), el('b', '', r ? r.mhz.toFixed(1) + ' MHz' : 'no reading')];
      if (r) parts.push(document.createTextNode(', ' + band(r.mhz) + (unsure(r) ? ' (low confidence)' : '')));
      if (l !== undefined) {
        parts.push(document.createTextNode(' \u00b7 LUF about '), el('b', '', (s.l.mhz === null ? 'over 30' : l.toFixed(1)) + ' MHz'));
        if (s.l.flare) parts.push(document.createTextNode(' (raised by a flare)'));
        if (r && l >= r.mhz) parts.push(document.createTextNode(', no voice window'));
      }
      read.replaceChildren.apply(read, parts);
    }
    function pick(i) {
      picked = i;
      Array.prototype.forEach.call(bars.children, function (b, n) { b.classList.toggle('on', n === i); });
      if (i < 0) say('Now', { r: last && last.r, l: slots[23].l || slots[22].l });
      else say(new Date(slots[i].hour * H).toLocaleTimeString([], { hour: 'numeric' }) + ' (' + utc(slots[i]) + ':00 UTC)', slots[i]);
    }
    slots.forEach(function (s, i) {
      var b = el('div', 'os-bar'), fill = b.appendChild(el('i', s.r ? 'm' + step(s.r.mhz) + (unsure(s.r) ? ' low' : '') : 'none'));
      if (s.r) fill.style.height = Math.max(4, s.r.mhz / top * 100) + '%';
      if (low(s) !== undefined) b.appendChild(el('u', 'm' + step(low(s)))).style.height = Math.max(8, low(s) / deep * 100) + '%';
      b.addEventListener('mouseenter', function () { pick(i); });
      b.addEventListener('click', function () { pick(i); });
      bars.appendChild(b);
      axis.appendChild(el('span', '', (s.hour % 6 === 0) ? utc(s) : ''));
    });
    bars.addEventListener('mouseleave', function () { pick(-1); });
    bars.addEventListener('blur', function () { pick(-1); });
    bars.addEventListener('keydown', function (e) {
      var d = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (!d) return;
      e.preventDefault(); e.stopPropagation();
      pick(picked < 0 ? 23 : Math.min(23, Math.max(0, picked + d)));
    });
    bars.tabIndex = 0; bars.setAttribute('role', 'group');
    bars.setAttribute('aria-label', 'Highest and estimated lowest usable HF frequency for each of the last 24 hours. Use the left and right arrow keys to read each hour.');
    STEPS.forEach(function (s, i) { key.appendChild(el('span', '', undefined, el('i', 'm' + i), el('span', '', s[1]))); });
    var title = el('span', 'os-muf-title', 'HF last 24 hours: MUF up, LUF down (estimate)');
    title.title = 'Highest usable frequency for a path of about 1,900 miles (3,000 km), measured at Millstone Hill, Massachusetts. LUF is the lowest usable frequency, estimated for SSB voice at 100 watts on the same path.';
    pick(-1);
    return el('div', 'os-muf', undefined, el('div', 'os-muf-head', undefined, title, read), bars, axis, key);
  }

  function draw(d) {
    d.vhf = d.vhf || []; d.hf = d.hf || []; d.geomagfield = d.geomagfield || '';
    if (!d.updated) ['sunspots', 'aindex', 'kindex', 'xray', 'heliumline', 'solarwind', 'magneticfield', 'protonflux', 'electonflux', 'aurora', 'latdegree'].forEach(function (k) { d[k] = 'NoRpt'; });
    var stats = el('div', 'os-stats', undefined,
      stat('Solar flux', Number(d.solarflux) > 0 ? d.solarflux : 'NoRpt', '', '', 'SFI: higher is better for the upper HF bands'),
      stat('Sunspots', d.sunspots),
      stat('A index', d.aindex, '', '', 'Daily average of geomagnetic activity'),
      stat('K index', d.kindex, level(d.kindex, 6, 7), '', 'Geomagnetic activity now, 0 to 9: lower is better'),
      stat('X-ray', d.xray, xray(d.xray), '', 'A, B and C are low; M and X can black out HF'),
      stat('304A', d.heliumline),
      stat('Solar wind', d.solarwind, level(d.solarwind, 500, 600), 'km/s'),
      stat('Bz', d.magneticfield, bz(d.magneticfield), 'nT', 'Negative lets the solar wind disturb conditions more'),
      stat('Protons', d.protonflux, level(d.protonflux, 1000, 100000)),
      stat('Electrons', d.electonflux),
      stat('Aurora', d.aurora),
      stat('Aurora lat.', d.latdegree, vhf((d.vhf.find(function (x) { return x.name === 'vhf-aurora'; }) || {}).value || ''), '\u00b0N', 'Lowest latitude the aurora reaches'));
    var get = function (n, t) { var b = d.hf.find(function (x) { return x.name === n && x.time === t; }); return b ? b.value : ''; };
    var bands = ['80m-40m', '30m-20m', '17m-15m', '12m-10m'].map(function (n) {
      return [n.replace('-', ' \u2013 '), [get(n, 'day'), hf(get(n, 'day'))], [get(n, 'night'), hf(get(n, 'night'))]];
    });
    var names = { northern_hemi: 'Aurora', europe_6m: '6m EsEU', europe_4m: '4m EsEU', europe: '2m EsEU', north_america: '2m EsNA' };
    var paths = Object.keys(names).map(function (k) {
      var p = d.vhf.find(function (x) { return x.location === k; }), v = p ? p.value : '';
      return [names[k], [v, vhf(v)]];
    });
    var geo = d.geomagfield.replace(/^VR /, 'VERY ').toLowerCase();
    var old = d.updated ? hoursOld(d.updated) : 0;
    var foot = el('div', 'os-foot', undefined,
      el('span', '', 'Geomagnetic field: ' + (geo || 'n/a')),
      el('span', '', 'Noise: ' + (d.signalnoise || 'n/a')),
      el('span', old > 3 || !d.updated ? 'os-old' : '', !d.updated ? 'No solar numbers for 24 hours' : old > 3 ? 'Old data: ' + age(old) + ' ago' : 'N0NBH, ' + clock(d.updated)),
      link('', 'https://prop.kc2g.com/', 'MUF: Millstone Hill, KC2G'),
      link('', ORIGINAL, 'Original picture'));
    foot.lastChild.title = 'Adds EME, flare probability and the MUF/MS bar';
    shade(); setTimeout(shade, 800);
    root.replaceChildren(sun(d), el('div', 'os-data', undefined, stats,
      el('div', 'os-tables', undefined, table(['HF', 'Day', 'Night'], bands), table(['VHF', 'Status'], paths)), mufBar(d.muf24, d.luf24), foot));
  }

  function load() {
    if (!root.isConnected) { clearInterval(window.odinSolarTimer); return; }
    fetch('/solar/solar.json', { cache: 'no-cache' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(draw)
      .catch(function () {
        if (root.querySelector('.os-data')) return;
        root.replaceChildren(link('os-foot', ORIGINAL, 'Solar data could not be loaded. Open the original picture.'));
      });
  }
  clearInterval(window.odinSolarTimer);
  window.odinSolarTimer = setInterval(load, 5 * 60 * 1000);
  load();
})();
