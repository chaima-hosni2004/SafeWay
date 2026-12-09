"""Build the occupant's cached, network-aware view from the current truth."""
import copy
import time

from ..config import POSITION_CONFIDENCE_MIN
from ..domain.building import NODES, label
from ..domain.world import World
from ..infrastructure.i18n import t
from .routing_service import steps_for


def phone_view(world: World, truth: dict) -> dict:
    """Return live state online or a safe, explicitly stale view offline."""
    if world.network_up or world.last_online is None:
        world.last_online = copy.deepcopy(truth)
        return truth
    view = copy.deepcopy(world.last_online)
    lang = view["lang"]
    seconds_offline = int(time.time() - (world.offline_since or time.time()))
    view.update(stale=True, stale_seconds=seconds_offline)
    view["ui"]["offline"] = True
    node = world.user["perceived"]
    view["position"].update(
        node=node, label=label(node, lang), floor=NODES[node]["floor"]
    )
    route = view["route"]
    view["position"]["confidence"] = world.user["confidence"]
    extra_messages = []
    route_matches_position = bool(
        route
        and node in route["path"]
        and not route.get("uncertain")
        and world.user["confidence"] >= POSITION_CONFIDENCE_MIN
    )
    if route_matches_position:
        route["path"] = route["path"][route["path"].index(node):]
        route["steps"] = steps_for(
            route["path"], lang, view["ui"]["detail"] == "detailed"
        )
    else:
        view["ui"]["generic_guidance"] = True
        if route:
            route["uncertain"] = True
            if world.user["confidence"] < POSITION_CONFIDENCE_MIN:
                guidance_key = (
                    "generic_pmr" if world.user["mobility"] == "pmr" else "generic"
                )
            else:
                guidance_key = "offline_route_missing"
                extra_messages.append({
                    "level": "warning",
                    "text": t(lang, guidance_key),
                    "rule": "R10",
                })
            route["steps"] = [{
                "node": None,
                "icon": "sign",
                "text": t(lang, guidance_key),
                "meters": 0,
            }]

    if world.user["confidence"] < POSITION_CONFIDENCE_MIN:
        view["position"]["certain"] = False
        view["ui"].update(needs_confirm_position=True, generic_guidance=True)
        if not any(message["rule"] == "R5" for message in view["messages"]):
            extra_messages.insert(0, {
                "level": "warning",
                "text": t(lang, "uncertain"),
                "rule": "R5",
            })
    view["messages"] = [
        {
            "level": "warning",
            "text": t(lang, "offline", s=seconds_offline),
            "rule": "R10",
        },
        *extra_messages,
        *view["messages"],
    ]
    return view
