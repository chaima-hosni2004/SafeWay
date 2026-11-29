/* Render the building graph as an SVG plan. */
const NS = 'http://www.w3.org/2000/svg';
const BAND = 160, VBW = 640;

function svgEl(tag, attrs = {}, text) {
  const element = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
  if (text !== undefined) element.textContent = text;
  return element;
}

function drawPlan(svg, building, options) {
  const floors = options.floors || building.floors.slice().reverse();
  const single = floors.length === 1;
  const bandY = floor => (3 - floor) * BAND;
  const nodes = Object.fromEntries(building.nodes.map(node => [node.id, node]));
  const lang = options.lang || 'fr';
  const hazards = new Set(options.hazards || []);
  const blocked = new Set(options.blocked || []);
  const saturated = new Set(options.saturated || []);
  const route = options.route || [];
  const onRoute = new Set(route);
  svg.replaceChildren();
  svg.setAttribute('class', 'plan');
  svg.setAttribute(
    'viewBox',
    single ? `0 ${bandY(floors[0])} ${VBW} ${BAND}` : `0 0 ${VBW} ${BAND * 4}`,
  );
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', lang === 'en' ? 'Building plan' : 'Plan du bâtiment');

  floors.forEach(floor => {
    svg.appendChild(svgEl('rect', {
      class: 'band', x: 2, y: bandY(floor) + 2, width: VBW - 4,
      height: BAND - 4, rx: 6,
    }));
    svg.appendChild(svgEl(
      'text',
      {class: 'floor-label', x: 10, y: bandY(floor) + 18},
      floor === 0
        ? (lang === 'en' ? 'Ground floor' : 'RDC')
        : (lang === 'en' ? `Floor ${floor}` : `Étage ${floor}`),
    ));
  });
  const isVisible = id => floors.includes(nodes[id].floor);
  const sameFloor = (a, b) => nodes[a].floor === nodes[b].floor;

  building.edges.forEach(edge => {
    if (!isVisible(edge.a) || !isVisible(edge.b)) return;
    if (single && !sameFloor(edge.a, edge.b)) return;
    const from = nodes[edge.a], to = nodes[edge.b];
    svg.appendChild(svgEl('line', {
      class: 'edge' + (edge.kind === 'stair' ? ' stair' : ''),
      x1: from.x, y1: from.y, x2: to.x, y2: to.y,
    }));
  });

  for (let index = 0; index < route.length - 1; index++) {
    const from = nodes[route[index]], to = nodes[route[index + 1]];
    if (!isVisible(from.id) || !isVisible(to.id)
        || (single && !sameFloor(from.id, to.id))) continue;
    const line = {x1: from.x, y1: from.y, x2: to.x, y2: to.y};
    svg.appendChild(svgEl('line', {class: 'route-casing', ...line}));
    svg.appendChild(svgEl('line', {class: 'route-line', ...line}));
    const midX = (from.x + to.x) / 2, midY = (from.y + to.y) / 2;
    const angle = Math.atan2(to.y - from.y, to.x - from.x) * 180 / Math.PI;
    svg.appendChild(svgEl('polygon', {
      class: 'route-arrow',
      points: '-7,-6 7,0 -7,6',
      transform: `translate(${midX},${midY}) rotate(${angle})`,
    }));
  }

  building.nodes.forEach(node => {
    if (!isVisible(node.id)) return;
    const classes = ['node', node.kind];
    if (hazards.has(node.id)) classes.push('hz');
    if (blocked.has(node.id)) classes.push('bl');
    if (onRoute.has(node.id)) classes.push('rt');
    if (saturated.has(node.id)) classes.push('sat');
    const group = svgEl('g', {class: classes.join(' ')});
    group.appendChild(svgEl('title', {}, building.labels[node.id][lang]));
    group.appendChild(svgEl('rect', {
      x: node.x - node.w / 2, y: node.y - node.h / 2,
      width: node.w, height: node.h, rx: 6,
    }));
    let text = node.id[0] === 'E'
      ? (lang === 'en' ? 'Exit ' : 'Sortie ') + node.id.slice(-1)
      : node.kind === 'zone'
        ? (lang === 'en' ? 'Wing ' : 'Aile ') + node.id[0]
        : node.kind === 'stair' ? 'S' + node.id[1] : 'Refuge';
    if (hazards.has(node.id)) text = '! ' + text;
    group.appendChild(svgEl('text', {x: node.x, y: node.y}, text));
    svg.appendChild(group);
    if (node.kind === 'exit' && options.exitLoad) {
      svg.appendChild(svgEl('text', {
        class: 'badge', x: node.x, y: node.y + node.h / 2 + 12,
      }, Math.round(options.exitLoad[node.id] * 100) + ' %'));
    }
  });

  const mark = (id, kind) => {
    if (!id || !isVisible(id)) return;
    const node = nodes[id];
    const cx = node.x - node.w / 2 + 12, cy = node.y - node.h / 2 + 12;
    if (kind === 'ring') {
      svg.appendChild(svgEl('circle', {class: 'me-ring', cx, cy, r: 11}));
    } else {
      svg.appendChild(svgEl('circle', {class: 'me-pulse', cx, cy, r: 9}));
      svg.appendChild(svgEl('circle', {class: 'me-dot', cx, cy, r: 8}));
    }
  };
  if (options.perceived && options.perceived !== options.me) {
    mark(options.perceived, 'ring');
  }
  mark(options.me, 'dot');
}
