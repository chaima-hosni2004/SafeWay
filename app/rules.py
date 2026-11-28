"""Moteur de règles ECA (Événement - Condition - Action) et construction de la vue adaptée.

Chaîne de traitement (cycle CADA du cours) :
  Collecte  -> World / ContextManager (mesures brutes)
  Analyse   -> mémoire d'hystérésis + conditions des règles
  Décision  -> règles de planification (exclusions, pénalités) puis routage
  Action    -> règles de présentation (contraste, voix, hors-ligne...) -> vue envoyée à l'IHM
"""
import copy
import time
from dataclasses import dataclass
from typing import Callable, Optional

from .building import NODES, EXITS, REFUGES, label, neighbours
from .bus import topic_match
from .i18n import t
from .routing import shortest_path, steps_for, edge_length

LEVEL_ORDER = {"critical": 0, "warning": 1, "info": 2}


def alarm_active(w) -> bool:
    return w.alarm_manual or bool(w.smoke)


@dataclass
class Rule:
    id: str
    name: str
    phase: int                       # 1 = planification, 2 = présentation
    events: tuple                    # topics déclencheurs (E)
    condition_text: str              # texte de la condition (C)
    action_text: str                 # texte de l'action (A)
    initiative: str                  # système / mixte
    kind: str                        # présentation, contenu, navigation, interaction
    cond: Callable
    act: Callable
    post: Optional[Callable] = None  # exécuté après le calcul d'itinéraire


class Frame:
    """Résultat en construction pendant une évaluation."""

    def __init__(self, w):
        self.w = w
        self.lang = w.user["lang"]
        self.excluded, self.penalties = set(), {}
        self.no_stairs = False
        self.prefer_refuge = False
        self.uncertain = False
        self.route = None
        self.status = "normal"
        self.msgs = []
        self.ui = dict(contrast="normal", font_scale=1.0, audio=False, vibration=False, flash=False,
                       simplified=False, offline=False, eco=False, lang=self.lang, detail="short",
                       needs_confirm_position=False, generic_guidance=False)

    def say(self, level, key, rule, **kw):
        self.msgs.append({"level": level, "text": t(self.lang, key, **kw), "rule": rule})


# ------------------------------------------------------------------ règles de planification
def r_alarm_act(f):
    f.say("critical", "alarm", "R0")


def r_danger_act(f):
    for z in f.w.smoke:
        f.excluded.add(z)
        for n in neighbours(z):
            f.penalties[n] = f.penalties.get(n, 0) + 8   # on évite de longer la fumée
    zones = ", ".join(label(z, f.lang) for z in sorted(f.w.smoke))
    f.say("warning", "danger", "R1", zones=zones)


def r_blocked_act(f):
    f.excluded |= f.w.blocked
    f.say("warning", "blocked", "R2", nodes=", ".join(label(n, f.lang) for n in sorted(f.w.blocked)))


def r_saturation_act(f):
    for e in f.w.saturated:
        f.penalties[e] = f.penalties.get(e, 0) + 60


def r_saturation_post(f):
    r = f.route
    if f.status == "evacuation" and r and NODES[r["target"]]["kind"] == "exit" and r["target"] not in f.w.saturated:
        f.say("info", "saturated", "R3", exit=", ".join(label(e, f.lang) for e in sorted(f.w.saturated)),
              alt=label(r["target"], f.lang))


def r_pmr_act(f):
    f.no_stairs = True
    f.prefer_refuge = True
    f.say("warning", "pmr", "R4")


def r_uncertain_act(f):
    f.uncertain = True
    f.ui["needs_confirm_position"] = True
    f.ui["generic_guidance"] = True
    f.say("warning", "uncertain", "R5")


# ------------------------------------------------------------------ règles de présentation
def r_silent_act(f):
    f.ui.update(vibration=True, flash=True, audio=False)
    f.say("info", "silent", "R6")


def r_lowvis_act(f):
    f.ui.update(contrast="high", font_scale=1.4, audio=True, vibration=True, simplified=True)
    f.say("warning", "lowvis", "R7")


def r_eco_act(f):
    f.ui.update(eco=True, simplified=True)
    f.say("info", "eco", "R8")


def r_visitor_act(f):
    f.ui["detail"] = "detailed"


RULES = [
    Rule("R0", "Alerte incendie", 1, ("alarm/#", "sensors/smoke/+"),
         "alarme manuelle active OU au moins une zone enfumée", "afficher l’alerte et passer en mode évacuation",
         "système", "contenu", lambda w: alarm_active(w), r_alarm_act),
    Rule("R1", "Zone dangereuse", 1, ("sensors/smoke/+",),
         "fumée détectée OU température > 60 °C dans une zone", "retirer la zone du graphe et recalculer l’itinéraire",
         "système", "navigation", lambda w: bool(w.smoke), r_danger_act),
    Rule("R2", "Passage bloqué", 1, ("sensors/door/+",),
         "une porte ou un escalier est signalé bloqué", "exclure le passage et recalculer l’itinéraire",
         "système", "navigation", lambda w: bool(w.blocked), r_blocked_act),
    Rule("R3", "Sortie saturée", 1, ("sensors/counter/+",),
         "densité d’une sortie ≥ 80 % (retour à la normale à ≤ 60 %, hystérésis)",
         "pénaliser la sortie et recommander une sortie moins chargée",
         "système", "contenu", lambda w: bool(w.saturated), r_saturation_act, r_saturation_post),
    Rule("R4", "Profil PMR", 1, ("user/+/profile",),
         "mobilité = PMR", "exclure les escaliers, viser la zone refuge et signaler le besoin d'assistance à la supervision",
         "système", "navigation", lambda w: w.user["mobility"] == "pmr", r_pmr_act),
    Rule("R5", "Position incertaine", 1, ("user/+/position", "sensors/beacon/status", "user/+/confirm"),
         "confiance de la position < 50 % (balises en panne ou signal faible)",
         "afficher des consignes générales et demander de confirmer la zone",
         "mixte", "interaction", lambda w: w.user["confidence"] < 0.5, r_uncertain_act),
    Rule("R6", "Mode silencieux", 2, ("device/+/silent",),
         "mode silencieux activé", "alerter par vibration et flash lumineux",
         "système", "présentation", lambda w: w.user["silent"], r_silent_act),
    Rule("R7", "Visibilité réduite", 2, ("sensors/smoke/+", "user/+/position"),
         "fumée dans la zone de l’utilisateur ou une zone voisine",
         "contraste élevé, grands caractères, guidage vocal et vibration (règle de sécurité prioritaire sur R6)",
         "système", "présentation", lambda w: any(z in w.smoke for z in [w.user["node"], *neighbours(w.user["node"])]),
         r_lowvis_act),
    Rule("R8", "Économie d’énergie", 2, ("device/+/battery",),
         "batterie < 15 % (retour à la normale à ≥ 20 %)", "affichage simplifié et sobre",
         "système", "présentation", lambda w: w.eco, r_eco_act),
    Rule("R9", "Visiteur non familier", 2, ("user/+/profile",),
         "l’utilisateur ne connaît pas le bâtiment", "ajouter des repères visuels aux consignes",
         "système", "contenu", lambda w: not w.user["familiar"], r_visitor_act),
    Rule("R10", "Mode hors-ligne", 2, ("device/+/network",),
         "le téléphone n’a plus de connexion au serveur edge",
         "afficher la dernière information connue, le plan en cache et un bandeau explicite",
         "système", "présentation", lambda w: not w.network_up, lambda f: None),
]


def rules_public():
    return [{"id": r.id, "name": r.name, "event": ", ".join(r.events), "condition": r.condition_text,
             "action": r.action_text, "initiative": r.initiative, "kind": r.kind} for r in RULES]


# ------------------------------------------------------------------ évaluation
def update_memory(w):
    """Hystérésis : deux seuils distincts pour entrer et sortir d'un mode (évite le flickering)."""
    for ex, load in w.exit_load.items():
        if load >= 0.80:
            w.saturated.add(ex)
        elif load <= 0.60:
            w.saturated.discard(ex)
    b = w.user["battery"]
    if b < 15:
        w.eco = True
    elif b >= 20:
        w.eco = False
    w.assistance_required = w.user["mobility"] == "pmr" and alarm_active(w)


def compute_route(f):
    w, u = f.w, f.w.user
    if not alarm_active(w):
        f.status = "normal"
        return
    start = u["perceived"]
    floor = NODES[start]["floor"]
    refuge_only = f.prefer_refuge and floor > 0
    targets = REFUGES if refuge_only else EXITS
    if start in targets:
        f.status = "safe" if NODES[start]["kind"] == "exit" else "refuge"
        f.route = {"path": [start], "target": start, "distance": 0, "steps": []}
        return
    res = shortest_path(start, targets, frozenset(f.excluded), f.penalties, f.no_stairs)
    if res is None:
        if not refuge_only and floor > 0:
            refuge_res = shortest_path(start, REFUGES, frozenset(f.excluded), f.penalties, f.no_stairs)
            if refuge_res is not None:
                _, path = refuge_res
                if len(path) == 1:
                    f.status = "refuge"
                    f.route = {"path": path, "target": path[-1], "distance": 0, "steps": []}
                    return
                f.say("warning", "refuge_fallback", "R1", dest=label(path[-1], f.lang))
            else:
                path = None
        else:
            path = None
        if path is None:
            f.status = "no_route"
            f.say("critical", "noroute", "R1")
            return
    else:
        _, path = res
    f.status = "evacuation"
    dist = sum(edge_length(path[i], path[i + 1]) for i in range(len(path) - 1))
    f.route = {"path": path, "target": path[-1], "distance": dist, "steps": []}


def evaluate(w, topic: Optional[str] = None, payload: Optional[dict] = None) -> dict:
    """Évalue toutes les règles sur l'état courant et retourne la vue « vérité terrain »."""
    update_memory(w)
    f = Frame(w)
    fired = {r.id: bool(r.cond(w)) for r in RULES}
    triggered = [{"id": r.id, "name": r.name, "fired": fired[r.id]}
                 for r in RULES if topic and any(topic_match(p, topic) for p in r.events)]

    for r in RULES:
        if r.phase == 1 and fired[r.id]:
            r.act(f)
    compute_route(f)
    w.assistance_required = alarm_active(w) and (
        w.user["mobility"] == "pmr"
        or f.status in ("refuge", "no_route")
        or (f.route is not None and NODES[f.route["target"]]["kind"] == "refuge")
    )
    for r in RULES:
        if r.phase == 2 and fired[r.id]:
            r.act(f)
    for r in RULES:
        if r.post and fired[r.id]:
            r.post(f)

    if f.status == "safe":
        f.say("info", "safe", "R0")
    elif f.status == "refuge":
        f.say("info", "refuge_reached", "R4")
    if f.status in ("normal",):
        f.msgs = [m for m in f.msgs if m["level"] != "critical"]
        f.say("info", "normal", "R0")

    if f.route is not None:
        if f.uncertain:
            f.route["uncertain"] = True
            guidance_key = "generic_pmr" if w.user["mobility"] == "pmr" else "generic"
            f.route["steps"] = [{"node": None, "icon": "sign", "text": t(f.lang, guidance_key), "meters": 0}]
        else:
            f.route["uncertain"] = False
            f.route["steps"] = steps_for(f.route["path"], f.lang, f.ui["detail"] == "detailed")

    node = w.user["perceived"]
    msgs = sorted(f.msgs, key=lambda m: LEVEL_ORDER[m["level"]])
    next_text = (f.route["steps"][0]["text"] if f.route and f.route["steps"] else None)
    view = {
        "t": time.time(), "status": f.status, "alarm": alarm_active(w), "lang": f.lang,
        "profile": {"mobility": w.user["mobility"], "familiar": w.user["familiar"]},
        "position": {"node": node, "label": label(node, f.lang), "floor": NODES[node]["floor"],
                     "confidence": w.user["confidence"], "certain": not f.uncertain},
        "route": f.route, "hazards": sorted(w.smoke), "blocked": sorted(w.blocked),
        "saturated": sorted(w.saturated), "ui": f.ui, "messages": msgs,
        "assistance_required": w.assistance_required, "stale": False, "stale_seconds": 0,
        "speech": next_text or t(f.lang, "audio_alarm") if alarm_active(w) else None,
        "safe_confirmed": w.user["safe_confirmed"],
    }
    if topic:
        w.log.append({"t": time.time(), "topic": topic, "payload": payload or {}, "rules": triggered})
    return view


def phone_view(w, truth: dict) -> dict:
    """Ce que le smartphone affiche réellement : identique à la vérité tant que le réseau fonctionne,
    sinon dernière information connue + plan en cache (mode dégradé)."""
    if w.network_up or w.last_online is None:
        w.last_online = copy.deepcopy(truth)
        return truth
    v = copy.deepcopy(w.last_online)
    lang = v["lang"]
    secs = int(time.time() - (w.offline_since or time.time()))
    v.update(stale=True, stale_seconds=secs)
    v["ui"]["offline"] = True
    node = w.user["perceived"]
    v["position"].update(node=node, label=label(node, lang), floor=NODES[node]["floor"])
    r = v["route"]
    v["position"]["confidence"] = w.user["confidence"]
    extra = []
    route_matches_position = bool(
        r and node in r["path"] and not r.get("uncertain") and w.user["confidence"] >= 0.5
    )
    if route_matches_position:
        r["path"] = r["path"][r["path"].index(node):]
        r["steps"] = steps_for(r["path"], lang, v["ui"]["detail"] == "detailed")
    else:
        v["ui"]["generic_guidance"] = True
        if r:
            r["uncertain"] = True
            if w.user["confidence"] < 0.5:
                guidance_key = "generic_pmr" if w.user["mobility"] == "pmr" else "generic"
            else:
                guidance_key = "offline_route_missing"
                extra.append({"level": "warning", "text": t(lang, guidance_key), "rule": "R10"})
            r["steps"] = [{"node": None, "icon": "sign", "text": t(lang, guidance_key), "meters": 0}]

    if w.user["confidence"] < 0.5:
        v["position"]["certain"] = False
        v["ui"].update(needs_confirm_position=True, generic_guidance=True)
        extra.insert(0, {"level": "warning", "text": t(lang, "uncertain"), "rule": "R5"})
    v["messages"] = [{"level": "warning", "text": t(lang, "offline", s=secs), "rule": "R10"}] + extra + v["messages"]
    return v
