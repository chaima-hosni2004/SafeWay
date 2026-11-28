/* Simulateur : publie des messages « capteurs » sur le bus et affiche l'état du système. */
let B = null, S = null, autoButton = null, autoTimer = null, autoRunning = false, autoBusy = false;
const $ = id => document.getElementById(id);
const sleep = ms => new Promise(r => setTimeout(r, ms));

function mk(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  kids.forEach(k => e.append(k));
  return e;
}
function ctl(label, ...nodes) {
  const w = mk('div', {className: 'row'}, ...nodes);
  return [mk('div', {className: 'ctl'}, mk('span', {textContent: label}), w)];
}
function select(options, value) {
  const s = mk('select');
  options.forEach(([v, l]) => s.append(mk('option', {value: v, textContent: l})));
  if (value) s.value = value;
  return s;
}
const btn = (text, cls, fn) => mk('button', {type: 'button', className: 'sbtn ' + (cls || ''), textContent: text, onclick: fn});
const ev = (t, p) => API.event(t, p);

async function init() {
  B = await API.get('/api/building');
  const zones = B.nodes.filter(n => n.kind === 'zone' || n.kind === 'stair');
  const zoneOpts = zones.map(n => [n.id, B.labels[n.id].fr]);
  const allOpts = B.nodes.filter(n => n.kind !== 'exit').map(n => [n.id, B.labels[n.id].fr]);

  // ----- capteurs
  const sensors = $('ctlSensors');
  const smokeSel = select(zoneOpts, 'SC2');
  const smokeTags = mk('div', {className: 'row', id: 'smokeTags'});
  const doorSel = select(zoneOpts, 'SB3');
  const doorTags = mk('div', {className: 'row', id: 'doorTags'});
  sensors.append(
    ...ctl('Alarme incendie', btn('Déclencher / arrêter', 'red', () => ev('alarm/fire', {active: !S.sim.alarm_manual}))),
    ...ctl('Fumée / chaleur', smokeSel, btn('Détecter', 'red', () => ev(`sensors/smoke/${smokeSel.value}`, {smoke: true, temp: 75}))),
    ...ctl('Zones enfumées', smokeTags),
    ...ctl('Porte / passage', doorSel, btn('Bloquer', '', () => ev(`sensors/door/${doorSel.value}`, {blocked: true}))),
    ...ctl('Passages bloqués', doorTags),
    mk('hr', {className: 'sep'})
  );
  ['EXIT_A', 'EXIT_B', 'EXIT_C'].forEach(x => {
    const out = mk('output', {id: 'load_' + x, textContent: '–'});
    const r = mk('input', {type: 'range', min: 0, max: 100, value: 15, id: 'rng_' + x});
    r.oninput = () => out.textContent = r.value + ' %';
    r.onchange = () => ev(`sensors/counter/${x}`, {load: r.value / 100});
    sensors.append(...ctl('Densité ' + B.labels[x].fr, r, out));
  });
  const beac = mk('input', {type: 'checkbox', id: 'beacons', checked: true});
  beac.onchange = () => ev('sensors/beacon/status', {ok: beac.checked});
  sensors.append(mk('hr', {className: 'sep'}), ...ctl('Balises BLE en service', beac));

  // ----- profil et appareil simulés de l'occupant
  const user = $('ctlUser');
  const posSel = select(allOpts, 'C3');
  posSel.id = 'posSel';
  const mob = select([['valide', 'Valide'], ['pmr', 'Mobilité réduite (fauteuil)']]);
  const lang = select([['fr', 'Français'], ['en', 'English']]);
  const fam = mk('input', {type: 'checkbox', checked: true});
  const sendProfile = () => ev('user/u1/profile', {mobility: mob.value, lang: lang.value, familiar: fam.checked});
  [mob, lang, fam].forEach(c => c.onchange = sendProfile);
  const net = mk('input', {type: 'checkbox', id: 'net', checked: true});
  net.onchange = () => ev('device/u1/network', {up: net.checked});
  const bat = mk('input', {type: 'range', min: 5, max: 100, value: 80, id: 'bat'});
  const batOut = mk('output', {textContent: '80 %'});
  bat.oninput = () => batOut.textContent = bat.value + ' %';
  bat.onchange = () => ev('device/u1/battery', {level: +bat.value});
  const sil = mk('input', {type: 'checkbox', id: 'sil'});
  sil.onchange = () => ev('device/u1/silent', {on: sil.checked});
  autoButton = btn('Marche automatique', '', () => {
    if (autoRunning) { stopAutomatic(); return; }
    autoRunning = true;
    autoButton.classList.add('on');
    autoButton.textContent = 'Arrêter la marche automatique';
    showAdvanceNotice('');
    advanceAutomatically();
  });
  const stepButton = btn('Un pas', '', async () => {
    const state = await API.post('/api/sim/advance');
    render(state);
    showAdvanceNotice(advanceNotice(state));
  });
  user.append(
    ...ctl('Position réelle', posSel, btn('Déplacer', 'green', () => API.post('/api/sim/move', {node: posSel.value}))),
    ...ctl('Suivre l’itinéraire', stepButton, autoButton),
    mk('hr', {className: 'sep'}),
    ...ctl('Mobilité', mob), ...ctl('Langue', lang), ...ctl('Connaît le bâtiment', fam),
    mk('hr', {className: 'sep'}),
    ...ctl('Réseau du téléphone', net), ...ctl('Batterie', bat, batOut), ...ctl('Mode silencieux', sil)
  );

  // ----- scénarios
  const reset = () => {
    stopAutomatic();
    return API.post('/api/sim/reset').then(() => { posSel.value = 'C3'; });
  };
  const run = async steps => { await reset(); await sleep(300); for (const s of steps) { await s(); await sleep(700); } };
  const scn = $('scn');
  scn.append(
    btn('Réinitialiser', '', reset),
    btn('S1 · Fumée dans l’escalier C', 'red', () => run([() => ev('alarm/fire', {active: true}), () => ev('sensors/smoke/SC2', {smoke: true, temp: 75})])),
    btn('S2 · Personne en fauteuil', 'red', () => run([
      () => { posSel.value = 'B2'; return API.post('/api/sim/move', {node: 'B2'}); },
      () => ev('user/u1/profile', {mobility: 'pmr'}), () => ev('alarm/fire', {active: true})])),
    btn('S3 · Mode dégradé', 'red', () => run([
      () => ev('alarm/fire', {active: true}), () => ev('sensors/beacon/status', {ok: false}),
      () => ev('device/u1/network', {up: false}),
      () => ev('sensors/smoke/SC2', {smoke: true, temp: 75}),
      () => ev('sensors/smoke/C3', {smoke: true, temp: 80})])),
    btn('S4 · Sortie saturée', 'red', () => run([
      () => ev('alarm/fire', {active: true}), () => ev('sensors/counter/EXIT_C', {load: 0.92})])),
    btn('S5 · Sorties inaccessibles → refuge', 'red', () => run([
      () => ev('alarm/fire', {active: true}),
      () => ev('sensors/smoke/C3', {smoke: true, temp: 80}),
      () => ev('sensors/smoke/SC2', {smoke: true, temp: 80}),
      () => ev('sensors/door/B1', {blocked: true}),
      () => ev('sensors/door/B2', {blocked: true}),
      () => ev('sensors/door/SB0', {blocked: true})])),
    btn('S6 · Aucun passage sûr', 'red', () => run([
      () => ev('alarm/fire', {active: true}),
      () => ev('sensors/smoke/C3', {smoke: true, temp: 80}),
      () => ev('sensors/smoke/SC2', {smoke: true, temp: 80}),
      () => ev('sensors/door/B3', {blocked: true}),
      () => ev('sensors/door/SC3', {blocked: true})])));

  connect(render, ok => { const c = $('chipWs'); c.textContent = ok ? 'serveur connecté' : 'serveur injoignable'; c.className = 'chip ' + (ok ? 'green' : 'red'); });
}

function showAdvanceNotice(message) {
  const notice = $('simNotice');
  notice.textContent = message;
  notice.hidden = !message;
}

function advanceNotice(state) {
  const reason = state.sim.advance_blocked_reason;
  if (reason === 'exit_reached') return 'La sortie est atteinte. Déplacement automatique arrêté.';
  if (reason === 'refuge_reached') return 'La zone refuge est atteinte. Déplacement automatique arrêté.';
  if (reason === 'no_safe_route') return 'Aucun itinéraire sûr n’est accessible depuis la position réelle.';
  if (reason === 'unsafe_route') return 'Déplacement arrêté : le trajet contient une zone enfumée ou bloquée.';
  if (reason === 'position_mismatch') return 'Position incohérente : l’occupant simulé n’est pas au début de son itinéraire.';
  if (reason === 'no_alert') return 'Aucune alerte active : aucun déplacement ne peut être simulé.';
  if (reason === 'route_complete') return 'Itinéraire terminé.';
  if (state.sim.status === 'safe') return 'La sortie est atteinte. Déplacement automatique arrêté.';
  if (state.sim.status === 'refuge') return 'La zone refuge est atteinte. Déplacement automatique arrêté.';
  if (state.sim.status === 'no_route') return 'Aucun itinéraire sûr n’est accessible depuis la position réelle.';
  if (state.sim.status !== 'evacuation' || !state.sim.route || state.sim.route.path.length < 2) {
    return 'Aucun itinéraire sûr à suivre.';
  }
  return '';
}

function stopAutomatic(message) {
  if (autoTimer !== null) clearTimeout(autoTimer);
  autoTimer = null;
  autoRunning = false;
  if (autoButton) {
    autoButton.classList.remove('on');
    autoButton.textContent = 'Marche automatique';
  }
  showAdvanceNotice(message || '');
}

async function advanceAutomatically() {
  if (!autoRunning || autoBusy) return;
  autoBusy = true;
  try {
    const state = await API.post('/api/sim/advance');
    render(state);
    const message = advanceNotice(state);
    if (message) stopAutomatic(message);
  } catch (error) {
    stopAutomatic('Déplacement automatique interrompu : erreur de communication.');
    console.error('Impossible de faire avancer l’occupant simulé.', error);
  } finally {
    autoBusy = false;
  }
  if (autoRunning) autoTimer = setTimeout(advanceAutomatically, 1800);
}

function tags(container, items, onRemove, amber) {
  container.replaceChildren(...items.map(i => mk('button', {type: 'button', className: 'tag' + (amber ? ' amber' : ''),
    textContent: B.labels[i].fr + '  ×', onclick: () => onRemove(i), title: 'Retirer'})));
  if (!items.length) container.append(mk('span', {textContent: 'aucun', style: 'color:#8aa194;font-size:.85rem'}));
}

function render(s) {
  S = s;
  const tr = s.truth, ph = s.phone, u = s.sim.user;
  const simulationRoute = s.sim.route;
  drawPlan($('plan'), B, {hazards: tr.hazards, blocked: tr.blocked, saturated: tr.saturated,
    route: simulationRoute ? simulationRoute.path : [], me: u.node, perceived: u.perceived,
    exitLoad: s.sim.exit_load, lang: 'fr'});

  const cs = $('chipStatus');
  cs.textContent = 'Système : ' + ({normal: 'normal', evacuation: 'évacuation', safe: 'occupant en sécurité', refuge: 'occupant en zone refuge', no_route: 'aucun itinéraire'})[tr.status];
  cs.className = 'chip ' + (tr.status === 'evacuation' || tr.status === 'no_route' ? 'red' : tr.status === 'normal' ? '' : 'green');
  const routeChip = $('chipRoute');
  const routeText = s.sim.status === 'evacuation' && simulationRoute
    ? `Trajet simulé : ${B.labels[simulationRoute.target].fr}`
    : s.sim.status === 'safe' ? 'Sortie atteinte'
      : s.sim.status === 'refuge' ? 'Occupant dans une zone refuge'
        : s.sim.status === 'no_route' ? 'Aucun trajet sûr depuis la position réelle'
          : 'Trajet simulé : en attente d’alerte';
  routeChip.textContent = routeText;
  routeChip.className = 'chip ' + (s.sim.status === 'evacuation' ? 'green' : s.sim.status === 'no_route' ? 'red' : '');
  const cp = $('chipPhone');
  cp.textContent = ph.stale ? `Téléphone : hors-ligne (${ph.stale_seconds} s)` : 'Téléphone : synchronisé';
  cp.className = 'chip ' + (ph.stale ? 'amber' : 'green');

  tags($('smokeTags'), Object.keys(s.sim.smoke), z => ev(`sensors/smoke/${z}`, {smoke: false, temp: 20}));
  tags($('doorTags'), s.sim.blocked, d => ev(`sensors/door/${d}`, {blocked: false}), true);
  for (const [x, v] of Object.entries(s.sim.exit_load)) {
    const r = $('rng_' + x), o = $('load_' + x);
    if (r && document.activeElement !== r) { r.value = Math.round(v * 100); o.textContent = Math.round(v * 100) + ' %'; }
  }
  $('beacons').checked = s.sim.beacons_ok;
  $('net').checked = s.sim.network_up;
  $('sil').checked = u.silent;
  if (document.activeElement !== $('bat')) $('bat').value = u.battery;

}
init();
