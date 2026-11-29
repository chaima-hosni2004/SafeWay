"""Modèle du bâtiment : graphe de zones (gestionnaire de contexte spatial).

Nœuds : zones (A, B, C par étage), escaliers (SB, SC), zones refuge (R) et sorties (EXIT_*).
Arêtes : longueur en mètres et type (corridor, link, stair, exit).
Les coordonnées (x, y) servent uniquement au dessin schématique de l'IHM.
"""
from ..infrastructure.i18n import t

FLOORS = [0, 1, 2, 3]
BAND = 160  # hauteur du dessin d'un étage
ZX = {"A": 120, "B": 320, "C": 520}


def _band_y(floor: int) -> int:
    return (3 - floor) * BAND


def build():
    nodes, edges = {}, []

    def node(nid, kind, floor, x, y, w, h):
        nodes[nid] = {"id": nid, "kind": kind, "floor": floor, "x": x, "y": y, "w": w, "h": h}

    def edge(a, b, length, kind):
        edges.append({"a": a, "b": b, "length": length, "kind": kind})

    for f in FLOORS:
        by = _band_y(f)
        for w in "ABC":
            node(f"{w}{f}", "zone", f, ZX[w], by + 45, 90, 44)
        node(f"SB{f}", "stair", f, 395, by + 112, 34, 30)
        node(f"SC{f}", "stair", f, 595, by + 112, 34, 30)
        edge(f"A{f}", f"B{f}", 20, "corridor")
        edge(f"B{f}", f"C{f}", 20, "corridor")
        edge(f"B{f}", f"SB{f}", 5, "link")
        edge(f"C{f}", f"SC{f}", 5, "link")
        if f > 0:
            node(f"R{f}", "refuge", f, 220, by + 120, 76, 30)
            edge(f"B{f}", f"R{f}", 6, "link")
            edge(f"SB{f}", f"SB{f-1}", 12, "stair")
            edge(f"SC{f}", f"SC{f-1}", 12, "stair")

    by0 = _band_y(0)
    node("EXIT_A", "exit", 0, 40, by0 + 45, 60, 44)
    node("EXIT_B", "exit", 0, 430, by0 + 120, 60, 30)
    node("EXIT_C", "exit", 0, 560, by0 + 120, 60, 30)
    edge("A0", "EXIT_A", 8, "exit")
    edge("B0", "EXIT_B", 10, "exit")
    edge("C0", "EXIT_C", 8, "exit")
    return nodes, edges


NODES, EDGES = build()
ADJ = {}
for e in EDGES:
    ADJ.setdefault(e["a"], []).append((e["b"], e["length"], e["kind"]))
    ADJ.setdefault(e["b"], []).append((e["a"], e["length"], e["kind"]))

EXITS = [n for n, d in NODES.items() if d["kind"] == "exit"]
REFUGES = [n for n, d in NODES.items() if d["kind"] == "refuge"]
ZONES = [n for n, d in NODES.items() if d["kind"] in ("zone", "stair")]


def floor_name(floor: int, lang: str) -> str:
    return t(lang, "floor0") if floor == 0 else t(lang, "floor", n=floor)


def label(nid: str, lang: str = "fr") -> str:
    d = NODES[nid]
    f = floor_name(d["floor"], lang)
    if d["kind"] == "zone":
        return f"{t(lang, 'wing', w=nid[0])} – {f}"
    if d["kind"] == "stair":
        return f"{t(lang, 'stair', w=nid[1])} – {f}"
    if d["kind"] == "refuge":
        return f"{t(lang, 'refuge')} – {f}"
    return t(lang, "exit", w=nid[-1])


def neighbours(nid: str):
    return [b for b, _, _ in ADJ.get(nid, [])]


def public():
    return {
        "nodes": list(NODES.values()),
        "edges": EDGES,
        "floors": FLOORS,
        "band": BAND,
        "labels": {n: {"fr": label(n, "fr"), "en": label(n, "en")} for n in NODES},
    }
