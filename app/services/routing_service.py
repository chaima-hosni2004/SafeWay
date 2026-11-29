"""Calcul d'itinéraire : Dijkstra sur le graphe filtré par le moteur de règles."""
import heapq
from ..domain.building import ADJ, NODES, label, floor_name
from ..infrastructure.i18n import t


def shortest_path(start, targets, excluded=frozenset(), penalties=None, no_stairs=False):
    """Retourne (coût, chemin) vers la cible la moins coûteuse, ou None."""
    penalties = penalties or {}
    targets = set(targets)
    dist = {start: 0.0}
    prev = {}
    heap = [(0.0, start)]
    done = set()
    while heap:
        d, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        if u in targets:
            path = [u]
            while path[-1] != start:
                path.append(prev[path[-1]])
            return d, list(reversed(path))
        for v, length, kind in ADJ.get(u, []):
            if v in excluded and v != start:
                continue
            if no_stairs and kind == "stair":
                continue
            nd = d + length + penalties.get(v, 0)
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(heap, (nd, v))
    return None


def edge_length(a, b):
    for v, length, _ in ADJ[a]:
        if v == b:
            return length
    return 0


def steps_for(path, lang="fr", detailed=False):
    """Transforme un chemin en consignes lisibles (fusion des étages d'escalier)."""
    steps, i = [], 0
    while i < len(path) - 1:
        a, b = path[i], path[i + 1]
        na, nb = NODES[a], NODES[b]
        if na["kind"] == "stair" and nb["kind"] == "stair":
            j = i + 1
            while j + 1 < len(path) and NODES[path[j + 1]]["kind"] == "stair" and NODES[path[j]]["kind"] == "stair" \
                    and NODES[path[j + 1]]["floor"] != NODES[path[j]]["floor"]:
                j += 1
            end = path[j]
            steps.append({"node": end, "icon": "stairs",
                          "text": t(lang, "stairs_down", stair=t(lang, "stair", w=a[1]), floor=floor_name(NODES[end]["floor"], lang)),
                          "meters": sum(edge_length(path[k], path[k + 1]) for k in range(i, j))})
            i = j
            continue
        if nb["kind"] == "exit":
            steps.append({"node": b, "icon": "exit", "text": t(lang, "exit_step", dest=label(b, lang)),
                          "meters": edge_length(a, b)})
        elif nb["kind"] == "refuge":
            steps.append({"node": b, "icon": "refuge",
                          "text": t(lang, "refuge_step", floor=floor_name(nb["floor"], lang)),
                          "meters": edge_length(a, b)})
        else:
            steps.append({"node": b, "icon": "walk", "text": t(lang, "walk", dest=label(b, lang), m=edge_length(a, b)),
                          "meters": edge_length(a, b)})
        i += 1
    if detailed and steps:
        steps.append({"node": path[-1], "icon": "sign", "text": t(lang, "hint_signs"), "meters": 0})
    return steps
