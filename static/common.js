/* Fonctions communes : API, WebSocket, dessin du plan SVG. */
const NS = 'http://www.w3.org/2000/svg';
const BAND = 160, VBW = 640;

const API = {
  async post(path, body) {
    const r = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})});
    return r.json();
  },
  event: (topic, payload = {}) => API.post('/api/event', {topic, payload}),
  get: (path) => fetch(path).then(r => r.json()),
};

function connect(onState, onStatus) {
  let ws, retry = 500;
  const open = () => {
    ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
    ws.onopen = () => { retry = 500; onStatus && onStatus(true); };
    ws.onmessage = (m) => onState(JSON.parse(m.data));
    ws.onclose = () => { onStatus && onStatus(false); setTimeout(open, retry); retry = Math.min(retry * 2, 5000); };
  };
  open();
}

function svgEl(tag, attrs = {}, text) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}

/* Dessine le bâtiment. o = {floors, hazards, blocked, route, me, perceived, saturated, exitLoad, lang} */
function drawPlan(svg, B, o) {
  const floors = o.floors || B.floors.slice().reverse();
  const single = floors.length === 1;
  const byOf = f => (3 - f) * BAND;
  const nodes = Object.fromEntries(B.nodes.map(n => [n.id, n]));
  const lang = o.lang || 'fr';
  const hz = new Set(o.hazards || []), bl = new Set(o.blocked || []), sat = new Set(o.saturated || []);
  const route = o.route || [];
  const onRoute = new Set(route);
  svg.replaceChildren();
  svg.setAttribute('class', 'plan');
  svg.setAttribute('viewBox', single ? `0 ${byOf(floors[0])} ${VBW} ${BAND}` : `0 0 ${VBW} ${BAND * 4}`);
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', lang === 'en' ? 'Building plan' : 'Plan du bâtiment');

  floors.forEach(f => {
    svg.appendChild(svgEl('rect', {class: 'band', x: 2, y: byOf(f) + 2, width: VBW - 4, height: BAND - 4, rx: 6}));
    svg.appendChild(svgEl('text', {class: 'floor-label', x: 10, y: byOf(f) + 18}, f === 0 ? (lang === 'en' ? 'Ground floor' : 'RDC') : (lang === 'en' ? `Floor ${f}` : `Étage ${f}`)));
  });
  const show = id => floors.includes(nodes[id].floor);
  const same = (a, b) => nodes[a].floor === nodes[b].floor;

  B.edges.forEach(e => {
    if (!show(e.a) || !show(e.b)) return;
    if (single && !same(e.a, e.b)) return;
    const a = nodes[e.a], b = nodes[e.b];
    svg.appendChild(svgEl('line', {class: 'edge' + (e.kind === 'stair' ? ' stair' : ''), x1: a.x, y1: a.y, x2: b.x, y2: b.y}));
  });

  for (let i = 0; i < route.length - 1; i++) {
    const a = nodes[route[i]], b = nodes[route[i + 1]];
    if (!show(a.id) || !show(b.id) || (single && !same(a.id, b.id))) continue;
    const line = {x1: a.x, y1: a.y, x2: b.x, y2: b.y};
    svg.appendChild(svgEl('line', {class: 'route-casing', ...line}));
    svg.appendChild(svgEl('line', {class: 'route-line', ...line}));
    const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2, ang = Math.atan2(b.y - a.y, b.x - a.x) * 180 / Math.PI;
    svg.appendChild(svgEl('polygon', {class: 'route-arrow', points: '-7,-6 7,0 -7,6', transform: `translate(${mx},${my}) rotate(${ang})`}));
  }

  B.nodes.forEach(n => {
    if (!show(n.id)) return;
    const cls = ['node', n.kind];
    if (hz.has(n.id)) cls.push('hz');
    if (bl.has(n.id)) cls.push('bl');
    if (onRoute.has(n.id)) cls.push('rt');
    if (sat.has(n.id)) cls.push('sat');
    const g = svgEl('g', {class: cls.join(' ')});
    g.appendChild(svgEl('title', {}, B.labels[n.id][lang]));
    g.appendChild(svgEl('rect', {x: n.x - n.w / 2, y: n.y - n.h / 2, width: n.w, height: n.h, rx: 6}));
    let txt = n.id[0] === 'E' ? (lang === 'en' ? 'Exit ' : 'Sortie ') + n.id.slice(-1)
      : n.kind === 'zone' ? (lang === 'en' ? 'Wing ' : 'Aile ') + n.id[0]
      : n.kind === 'stair' ? 'S' + n.id[1]
      : (lang === 'en' ? 'Refuge' : 'Refuge');
    if (hz.has(n.id)) txt = '! ' + txt;
    g.appendChild(svgEl('text', {x: n.x, y: n.y}, txt));
    svg.appendChild(g);
    if (n.kind === 'exit' && o.exitLoad) {
      svg.appendChild(svgEl('text', {class: 'badge', x: n.x, y: n.y + n.h / 2 + 12}, Math.round(o.exitLoad[n.id] * 100) + ' %'));
    }
  });

  const mark = (id, kind) => {
    if (!id || !show(id)) return;
    const n = nodes[id];
    if (kind === 'ring') svg.appendChild(svgEl('circle', {class: 'me-ring', cx: n.x - n.w / 2 + 12, cy: n.y - n.h / 2 + 12, r: 11}));
    else {
      const cx = n.x - n.w / 2 + 12, cy = n.y - n.h / 2 + 12;
      svg.appendChild(svgEl('circle', {class: 'me-pulse', cx, cy, r: 9}));
      svg.appendChild(svgEl('circle', {class: 'me-dot', cx, cy, r: 8}));
    }
  };
  if (o.perceived && o.perceived !== o.me) mark(o.perceived, 'ring');
  mark(o.me, 'dot');
}
