/* Application occupant : affiche la « vue téléphone » calculée par le serveur edge. */
const T = {
  fr: {normal: 'Bâtiment normal', evacuation: 'Évacuation', safe: 'En sécurité', refuge: 'Zone refuge', no_route: 'Aucun itinéraire sûr',
    idle: 'Aucune alerte en cours.', idleMeta: 'Cette application vous guidera en cas d’évacuation.',
    safe_t: 'Vous êtes à l’extérieur.', refuge_t: 'Attendez les secours ici.', noroute_t: 'Ne traversez pas un passage enfumé.',
    where: 'Vous êtes ici :', conf: 'fiabilité', to: 'jusqu’à', chooseZone: 'Choisissez votre zone…',
    mapTitle: 'Plan du bâtiment', routeMapTitle: 'Itinéraire d’évacuation',
    routeTo: 'Destination : {dest}', cachedRouteTo: 'Dernier itinéraire connu : {dest}',
    mapUncertain: 'Aucune ligne fiable : confirmez votre position.',
    mapNoRoute: 'Aucun itinéraire sûr depuis cette position.',
    confirmLabel: 'Confirmez votre zone actuelle', confirmBtn: 'Confirmer ma zone',
    safeBtn: 'Je suis en sécurité', safeDone: 'Présence confirmée', why: 'Pourquoi cet affichage ?',
    profileTitle: 'Mon profil d’évacuation',
    profileHelp: 'Ces informations permettent d’adapter les consignes à vos besoins.',
    adaptationOffer: 'Vous ne connaissez pas ce bâtiment. Préférez-vous des consignes détaillées ?',
    adaptationAccepted: 'Les consignes détaillées sont activées.',
    adaptationAccept: 'Accepter',
    adaptationRefuse: 'Refuser',
    adaptationCancel: 'Annuler cette adaptation',
    mobility: 'Mobilité', canUseStairs: 'Je peux utiliser les escaliers',
    cannotUseStairs: 'Je ne peux pas utiliser les escaliers', familiar: 'Je connais ce bâtiment',
    lost: 'Connexion à l’application perdue. Nouvelle tentative…', rule: 'règle'},
  en: {normal: 'Building normal', evacuation: 'Evacuation', safe: 'Safe', refuge: 'Refuge area', no_route: 'No safe route',
    idle: 'No alert in progress.', idleMeta: 'This app will guide you in case of evacuation.',
    safe_t: 'You are outside.', refuge_t: 'Wait here for rescuers.', noroute_t: 'Do not cross a smoky passage.',
    where: 'You are here:', conf: 'confidence', to: 'to', chooseZone: 'Choose your zone…',
    mapTitle: 'Building plan', routeMapTitle: 'Evacuation route',
    routeTo: 'Destination: {dest}', cachedRouteTo: 'Last known route: {dest}',
    mapUncertain: 'No reliable route line: confirm your location.',
    mapNoRoute: 'No safe route from this location.',
    confirmLabel: 'Confirm your current zone', confirmBtn: 'Confirm my zone',
    safeBtn: 'I am safe', safeDone: 'Presence confirmed', why: 'Why is the display like this?',
    profileTitle: 'My evacuation profile',
    profileHelp: 'This information helps tailor guidance to your needs.',
    adaptationOffer: 'You are unfamiliar with this building. Would you prefer detailed guidance?',
    adaptationAccepted: 'Detailed guidance is enabled.',
    adaptationAccept: 'Accept',
    adaptationRefuse: 'Decline',
    adaptationCancel: 'Undo this adaptation',
    mobility: 'Mobility', canUseStairs: 'I can use stairs',
    cannotUseStairs: 'I cannot use stairs', familiar: 'I know this building',
    lost: 'Connection to the app lost. Retrying…', rule: 'rule'},
};
const ICONS = {
  walk: '<path d="M8 32h42M36 16l16 16-16 16"/>',
  stairs: '<path d="M8 52h12V40h12V28h12V16h12"/><path d="M44 8v8h8"/>',
  exit: '<path d="M10 10h22v44H10z"/><path d="M26 32h30M46 22l10 10-10 10"/>',
  refuge: '<rect x="10" y="10" width="44" height="44" rx="6"/><path d="M24 44V20h10a7 7 0 0 1 0 14H24"/>',
  sign: '<path d="M32 8 58 54H6z"/><path d="M32 26v14M32 46v2"/>',
  idle: '<circle cx="32" cy="32" r="22"/><path d="M22 33l7 7 14-15"/>',
};

let B = null, phone = null, lastSig = '', zoneOptionsLang = '', confirmPositionActive = false;
const $ = id => document.getElementById(id);

API.get('/api/building').then(b => { B = b; if (phone) render(phone); });
connect(s => { phone = s.phone; $('banner').classList.remove('err'); if (B) render(phone); },
  ok => { if (!ok) { const b = $('banner'); b.hidden = false; b.classList.add('err'); b.textContent = T[phone ? phone.lang : 'fr'].lost; } });

$('langBtn').onclick = () => API.event('user/u1/profile', {lang: phone && phone.lang === 'fr' ? 'en' : 'fr'});
$('mobilitySelect').onchange = updateProfile;
$('familiarCheck').onchange = updateProfile;
$('zoneSel').onchange = () => { $('confirmBtn').disabled = !$('zoneSel').value; };
$('confirmBtn').onclick = () => API.event('user/u1/confirm', {node: $('zoneSel').value});
$('safeBtn').onclick = () => API.event('user/u1/safe', {});
$('adaptationAccept').onclick = () => submitAdaptation('accept');
$('adaptationRefuse').onclick = () => submitAdaptation('refuse');
$('adaptationCancel').onclick = () => submitAdaptation('cancel');

async function submitAdaptation(action) {
  try {
    await API.post('/api/adaptation', {action});
  } catch (error) {
    console.error('Impossible de modifier cette adaptation.', error);
    const banner = $('banner');
    banner.hidden = false;
    banner.classList.add('err');
    banner.textContent = error.message;
  }
}

function updateProfile() {
  API.event('user/u1/profile', {
    mobility: $('mobilitySelect').value,
    familiar: $('familiarCheck').checked,
  });
}

function alertUser(v) {
  const sig = [v.status, v.route && v.route.steps[0] && v.route.steps[0].text, v.hazards.join(), v.stale].join('|');
  if (sig === lastSig) return;
  lastSig = sig;
  if (v.status === 'normal') return;
  if (v.ui.vibration && navigator.vibrate) {
    try {
      navigator.vibrate([250, 120, 250]);
    } catch {
      // Vibration is an optional enhancement and must not interrupt other alerts.
    }
  }
  if (v.ui.flash) { document.body.classList.add('flash'); setTimeout(() => document.body.classList.remove('flash'), 1500); }
  if (v.ui.audio && 'speechSynthesis' in window && v.speech) {
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(v.speech);
    u.lang = v.lang === 'en' ? 'en-US' : 'fr-FR';
    speechSynthesis.speak(u);
  }
}

function render(v) {
  const L = T[v.lang], ui = v.ui;
  document.documentElement.lang = v.lang;
  document.documentElement.style.setProperty('--fs', ui.font_scale);
  document.body.classList.toggle('hc', ui.contrast === 'high');
  document.body.classList.toggle('eco', ui.eco);

  $('bar').dataset.status = v.status;
  $('statusText').textContent = L[v.status];
  $('profileTitle').textContent = L.profileTitle;
  $('profileHelp').textContent = L.profileHelp;
  $('mobilityLabel').textContent = L.mobility;
  $('mobilitySelect').options[0].textContent = L.canUseStairs;
  $('mobilitySelect').options[1].textContent = L.cannotUseStairs;
  $('familiarLabel').textContent = L.familiar;
  $('mobilitySelect').value = v.profile.mobility;
  $('familiarCheck').checked = v.profile.familiar;
  const adaptation = v.adaptation;
  const offer = $('adaptationOffer');
  offer.hidden = v.stale || !adaptation
    || !['pending', 'accepted'].includes(adaptation.status);
  if (!offer.hidden) {
    $('adaptationOfferText').textContent = adaptation.status === 'pending'
      ? L.adaptationOffer
      : L.adaptationAccepted;
    $('adaptationAccept').textContent = L.adaptationAccept;
    $('adaptationRefuse').textContent = L.adaptationRefuse;
    $('adaptationAccept').hidden = adaptation.status !== 'pending';
    $('adaptationRefuse').hidden = adaptation.status !== 'pending';
    $('adaptationCancel').textContent = L.adaptationCancel;
    $('adaptationCancel').hidden = adaptation.status !== 'accepted';
  }
  const banner = $('banner');
  if (v.stale) { banner.hidden = false; banner.textContent = v.messages[0].text; }
  else banner.hidden = true;

  const p = v.position;
  $('where').innerHTML = `${L.where} <b>${p.label}</b> · ${L.conf} ${Math.round(p.confidence * 100)} %`;

  // carte de direction
  const dir = $('direction'), r = v.route, step = r && r.steps && r.steps[0];
  dir.className = '';
  let icon = 'idle', text = L.idle, meta = L.idleMeta;
  if (v.status === 'evacuation' && step) {
    icon = step.icon; text = step.text;
    meta = r.uncertain ? '' : `${r.distance} m ${L.to} ${B ? B.labels[r.target][v.lang] : r.target}`;
    if (r.uncertain) dir.classList.add('alert');
  } else if (v.status === 'safe') { icon = 'exit'; text = L.safe_t; meta = ''; }
  else if (v.status === 'refuge') { icon = 'refuge'; text = L.refuge_t; meta = v.assistance_required ? v.messages.find(m => m.rule === 'R4').text : ''; }
  else if (v.status === 'no_route') { icon = 'sign'; text = L.noroute_t; meta = v.messages.find(m => m.level === 'critical' && m.rule === 'R1').text; dir.classList.add('alert'); }
  else dir.classList.add('idle');
  $('dirIcon').innerHTML = ICONS[icon] || ICONS.walk;
  $('dirText').textContent = text;
  $('dirMeta').textContent = meta;

  // Le plan reste visible même quand l'interface est simplifiée.
  $('planWrap').hidden = false;
  if (B) {
    const showRoute = v.status === 'evacuation' && r && !r.uncertain && r.path.length > 1;
    $('planTitle').textContent = showRoute ? L.routeMapTitle : L.mapTitle;
    const routeMapHint = $('routeMapHint');
    routeMapHint.hidden = true;
    routeMapHint.className = 'route-map-hint';
    if (showRoute) {
      const destination = B.labels[r.target][v.lang];
      routeMapHint.textContent = v.stale
        ? L.cachedRouteTo.replace('{dest}', destination)
        : L.routeTo.replace('{dest}', destination);
      routeMapHint.hidden = false;
    } else if (v.status === 'evacuation' && r && r.uncertain) {
      routeMapHint.textContent = L.mapUncertain;
      routeMapHint.classList.add('warning');
      routeMapHint.hidden = false;
    } else if (v.status === 'no_route') {
      routeMapHint.textContent = L.mapNoRoute;
      routeMapHint.classList.add('warning');
      routeMapHint.hidden = false;
    }
    drawPlan($('plan'), B, {
      floors: B.floors.slice().reverse(),
      hazards: v.hazards, blocked: v.blocked, saturated: v.saturated,
      route: showRoute ? r.path : [], me: p.node, lang: v.lang,
    });
  }

  // consignes
  $('steps').innerHTML = '';
  if (v.status === 'evacuation' && r) r.steps.forEach(s => {
    const li = document.createElement('li');
    li.innerHTML = `<span>${s.text}</span>` + (s.meters ? `<span class="m">${s.meters} m</span>` : '');
    $('steps').appendChild(li);
  });

  // confirmation de zone si position incertaine
  $('confirm').hidden = !ui.needs_confirm_position;
  if (ui.needs_confirm_position && B) {
    $('confirmLabel').textContent = L.confirmLabel;
    $('confirmBtn').textContent = L.confirmBtn;
    if (!confirmPositionActive) {
      $('zoneSel').value = '';
      $('confirmBtn').disabled = true;
    }
    if (zoneOptionsLang !== v.lang) {
      zoneOptionsLang = v.lang;
      $('zoneSel').innerHTML = `<option value="" selected disabled>${L.chooseZone}</option>` + B.nodes.filter(n => n.kind !== 'exit')
        .map(n => `<option value="${n.id}">${B.labels[n.id][v.lang]}</option>`).join('');
      $('zoneSel').value = '';
      $('confirmBtn').disabled = true;
    }
  }
  confirmPositionActive = ui.needs_confirm_position;
  // confirmation de présence
  const showSafe = v.status === 'safe';
  $('safeWrap').hidden = !showSafe;
  $('safeBtn').textContent = v.safe_confirmed ? L.safeDone : L.safeBtn;
  $('safeBtn').disabled = v.safe_confirmed;

  // explications (explicabilité des adaptations)
  $('whySum').textContent = L.why;
  $('why').open = !ui.simplified && v.status !== 'normal' ? $('why').open : false;
  $('msgs').innerHTML = v.messages.map(m =>
    `<li class="${m.level}">${m.text}<small>${L.rule} ${m.rule}</small></li>`).join('');

  alertUser(v);
}
