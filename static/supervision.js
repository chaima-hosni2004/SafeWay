/* Vue de supervision : synthèse en lecture seule de l'état simulé du bâtiment. */
let B = null;
const $ = id => document.getElementById(id);
const statusNames = {
  normal: 'Normal',
  evacuation: 'Évacuation en cours',
  safe: 'Occupant à l’extérieur',
  refuge: 'Occupant en zone refuge',
  no_route: 'Aucun itinéraire sûr',
};

function setChip(element, text, tone) {
  element.textContent = text;
  element.className = 'chip' + (tone ? ` ${tone}` : '');
}

function displayList(values, labels) {
  return values.length ? values.map(id => labels[id] ? labels[id].fr : id).join(', ') : 'Aucun';
}

function render(state) {
  const truth = state.truth;
  const user = state.sim.user;
  const status = statusNames[truth.status] || truth.status;

  $('bar').dataset.status = truth.status;
  $('statusText').textContent = status;
  $('alarmMetric').textContent = truth.alarm ? 'Alerte active' : 'Aucune alerte';
  $('alarmMetric').className = truth.alarm ? 'is-danger' : 'is-ok';
  $('hazardMetric').textContent = String(truth.hazards.length);
  $('blockedMetric').textContent = String(truth.blocked.length);
  $('networkMetric').textContent = state.sim.network_up ? 'Connecté' : 'Hors ligne';
  $('networkMetric').className = state.sim.network_up ? 'is-ok' : 'is-warning';

  const route = truth.route;
  const routeIsReliable = route && !route.uncertain && route.path.length > 1;
  const routePath = routeIsReliable ? route.path : [];
  drawPlan($('plan'), B, {
    floors: B.floors.slice().reverse(),
    hazards: truth.hazards,
    blocked: truth.blocked,
    saturated: truth.saturated,
    route: routePath,
    me: user.node,
    perceived: user.perceived,
    exitLoad: state.sim.exit_load,
    lang: 'fr',
  });
  const target = route && B.labels[route.target] ? B.labels[route.target].fr : null;
  if (route && route.uncertain) {
    setChip($('routeTarget'), 'Position incertaine · trajet masqué', 'amber');
  } else if (target) {
    setChip($('routeTarget'), `Destination : ${target}`, '');
  } else {
    setChip($('routeTarget'), 'Aucun itinéraire sûr', 'amber');
  }

  $('occupantPosition').textContent = truth.position.label;
  $('occupantConfidence').textContent = `${Math.round(truth.position.confidence * 100)} %`;
  $('occupantMobility').textContent = user.mobility === 'pmr' ? 'Mobilité réduite' : 'Peut utiliser les escaliers';
  $('occupantFamiliarity').textContent = user.familiar ? 'Connaît le bâtiment' : 'Découvre le bâtiment';
  $('occupantSafe').textContent = truth.safe_confirmed ? 'Confirmée' : 'Non confirmée';

  const assistanceCard = $('assistanceCard');
  assistanceCard.classList.toggle('needs-assistance', truth.assistance_required);
  $('assistanceStatus').textContent = truth.assistance_required
    ? 'Besoin d’assistance signalé à la supervision — coordination requise.'
    : 'Aucun besoin d’assistance signalé.';

  const incidents = [];
  if (truth.hazards.length) incidents.push(`Zones dangereuses : ${displayList(truth.hazards, B.labels)}`);
  if (truth.blocked.length) incidents.push(`Passages bloqués : ${displayList(truth.blocked, B.labels)}`);
  if (truth.saturated.length) incidents.push(`Sorties chargées : ${displayList(truth.saturated, B.labels)}`);
  if (!state.sim.beacons_ok) incidents.push('Balises de localisation indisponibles');
  $('incidentList').replaceChildren(...(incidents.length
    ? incidents.map(text => {
      const item = document.createElement('li');
      item.textContent = text;
      return item;
    })
    : [Object.assign(document.createElement('li'), {textContent: 'Aucun incident actif'})]));

  $('exitLoads').replaceChildren(...Object.entries(state.sim.exit_load).map(([id, load]) => {
    const item = document.createElement('div');
    item.className = 'exit-load';
    const label = document.createElement('span');
    label.textContent = B.labels[id].fr;
    const value = document.createElement('strong');
    value.textContent = `${Math.round(load * 100)} %`;
    item.append(label, value);
    return item;
  }));

}

async function init() {
  B = await API.get('/api/building');
  const initial = await API.get('/api/state');
  render(initial);
  connect(render, connected => {
    setChip($('chipWs'), connected ? 'Connecté' : 'Reconnexion…', connected ? 'green' : 'amber');
  });
}

init().catch(error => {
  setChip($('chipWs'), 'Erreur', 'red');
  console.error('Impossible de charger la supervision du bâtiment.', error);
});
