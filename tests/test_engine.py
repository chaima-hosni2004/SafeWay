"""Tests des règles ECA (mêmes cas que la section « Vérifier une adaptation » du cours)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from fastapi.testclient import TestClient
from app.infrastructure.event_bus import EventBus, topic_match
from app.domain.building import ADJ, EXITS, NODES
from app.domain.world import World
from app.services.context_service import ContextManager
from app.services.rule_engine import evaluate
from app.services.phone_view_service import phone_view
from app.main import app


@pytest.fixture
def env():
    w, bus = World(), EventBus()
    ContextManager(w, bus)
    return w, bus


@pytest.fixture
def sim_client():
    client = TestClient(app)
    client.post("/api/sim/reset")
    yield client
    client.post("/api/sim/reset")


def run(env, topic, payload):
    w, bus = env
    bus.publish(topic, payload)
    truth = evaluate(w, topic, payload)
    return truth, phone_view(w, truth)


def test_topic_match():
    assert topic_match("sensors/#", "sensors/smoke/C2")
    assert topic_match("user/+/profile", "user/u1/profile")
    assert not topic_match("sensors/smoke/+", "sensors/door/C2")


def test_t2_condition_false_no_adaptation(env):
    truth, _ = run(env, "sensors/counter/EXIT_A", {"load": 0.3})
    assert truth["status"] == "normal" and truth["route"] is None


def test_t1_alarm_gives_default_route_by_stair_C(env):
    truth, _ = run(env, "alarm/fire", {"active": True})
    assert truth["status"] == "evacuation"
    assert truth["route"]["path"][-1] == "EXIT_C" and "SC3" in truth["route"]["path"]


@pytest.mark.parametrize(("exit_id", "stair_id"), [("EXIT_B", "SB0"), ("EXIT_C", "SC0")])
def test_ground_floor_exits_do_not_overlap_stairs(exit_id, stair_id):
    exit_node, stair = NODES[exit_id], NODES[stair_id]
    assert (
        abs(exit_node["x"] - stair["x"]) >= (exit_node["w"] + stair["w"]) / 2
        or abs(exit_node["y"] - stair["y"]) >= (exit_node["h"] + stair["h"]) / 2
    )


@pytest.mark.parametrize("start", [node_id for node_id, node in NODES.items() if node["kind"] != "exit"])
def test_every_non_exit_node_has_a_baseline_exit_route(env, start):
    w, _ = env
    w.user.update(node=start, perceived=start)
    truth, _ = run(env, "alarm/fire", {"active": True})
    assert truth["status"] in ("evacuation", "refuge")
    assert truth["route"]["path"][0] == start
    assert truth["route"]["target"] in EXITS


@pytest.mark.parametrize(
    "hazard",
    [node_id for node_id, node in NODES.items() if node["kind"] in ("zone", "stair")],
)
def test_each_single_smoke_zone_from_c3_keeps_a_safe_exit_route(env, hazard):
    truth, _ = run(env, f"sensors/smoke/{hazard}", {"smoke": True, "temp": 80})
    assert truth["status"] == "evacuation"
    assert truth["route"]["target"] in EXITS
    assert all(node not in truth["hazards"] for node in truth["route"]["path"][1:])


def test_t1_smoke_in_stair_C_reroutes_by_B(env):
    run(env, "alarm/fire", {"active": True})
    truth, _ = run(env, "sensors/smoke/SC2", {"smoke": True, "temp": 70})
    path = truth["route"]["path"]
    assert "SC2" not in path and "SB3" in path and path[-1] == "EXIT_B"
    assert any("recalculé" in m["text"] for m in truth["messages"])


def test_t4_reversibility(env):
    run(env, "sensors/smoke/SC2", {"smoke": True, "temp": 70})
    truth, _ = run(env, "sensors/smoke/SC2", {"smoke": False, "temp": 20})
    run(env, "alarm/fire", {"active": True})
    truth, _ = run(env, "alarm/fire", {"active": True})
    assert truth["route"]["path"][-1] == "EXIT_C"


def test_pmr_goes_to_refuge_without_stairs(env):
    w, _ = env
    w.user.update(node="B2", perceived="B2")
    run(env, "alarm/fire", {"active": True})
    truth, _ = run(env, "user/u1/profile", {"mobility": "pmr"})
    assert truth["route"]["path"] == ["B2", "R2"]
    assert truth["assistance_required"] is True


def test_occupant_profile_is_available_in_adapted_view(env):
    truth, phone = run(env, "user/u1/profile", {"mobility": "pmr", "familiar": False})
    assert truth["profile"] == {"mobility": "pmr", "familiar": False}
    assert phone["profile"] == truth["profile"]


def test_supervision_page_is_available():
    client = TestClient(app)
    occupant = client.get("/")
    supervision = client.get("/supervision")
    simulator = client.get("/simulator")
    assert occupant.status_code == supervision.status_code == 200
    assert 'href="/supervision"' in occupant.text
    assert 'href="/"' in supervision.text
    assert 'href="/simulator"' not in supervision.text
    assert "Journal des événements" not in supervision.text
    assert "Journal des événements" not in simulator.text
    assert "Règles ECA" not in simulator.text
    assert "SafeWay" in occupant.text and "SafeWay" in supervision.text


def test_frontend_assets_are_served_from_layered_paths():
    client = TestClient(app)
    paths = (
        "/static/css/style.css",
        "/static/assets/safeway-logo.svg",
        "/static/js/services/api.js",
        "/static/js/components/plan.js",
        "/static/js/pages/occupant.js",
        "/static/js/pages/simulator.js",
        "/static/js/pages/supervision.js",
    )

    for path in paths:
        assert client.get(path).status_code == 200


def test_websocket_sends_initial_state():
    client = TestClient(app)
    with client.websocket_connect("/ws") as websocket:
        state = websocket.receive_json()

    assert state["type"] == "state"
    assert "truth" in state and "phone" in state


def test_exit_saturation_hysteresis(env):
    w, _ = env
    run(env, "alarm/fire", {"active": True})
    run(env, "sensors/counter/EXIT_C", {"load": 0.9})
    assert "EXIT_C" in w.saturated
    run(env, "sensors/counter/EXIT_C", {"load": 0.7})
    assert "EXIT_C" in w.saturated          # entre 60 % et 80 % : on ne bascule pas
    run(env, "sensors/counter/EXIT_C", {"load": 0.5})
    assert "EXIT_C" not in w.saturated


def test_saturated_exit_changes_target(env):
    run(env, "alarm/fire", {"active": True})
    truth, _ = run(env, "sensors/counter/EXIT_C", {"load": 0.95})
    assert truth["route"]["path"][-1] != "EXIT_C"


def test_t3_missing_value_beacons_down_is_explicit(env):
    run(env, "alarm/fire", {"active": True})
    truth, _ = run(env, "sensors/beacon/status", {"ok": False})
    assert truth["ui"]["needs_confirm_position"] and truth["route"]["uncertain"]
    assert truth["route"]["steps"][0]["icon"] == "sign"      # pas de fausse certitude
    assert "confirmez votre zone" in truth["route"]["steps"][0]["text"].lower()


def test_low_visibility_overrides_silent_mode(env):
    run(env, "device/u1/silent", {"on": True})
    truth, _ = run(env, "sensors/smoke/C3", {"smoke": True, "temp": 80})
    assert truth["ui"]["contrast"] == "high" and truth["ui"]["audio"] is True


def test_battery_hysteresis(env):
    w, _ = env
    run(env, "device/u1/battery", {"level": 12})
    assert w.eco
    run(env, "device/u1/battery", {"level": 17})
    assert w.eco                              # 15-20 % : mode conservé
    run(env, "device/u1/battery", {"level": 25})
    assert not w.eco


def test_offline_rule_is_visible_before_any_cached_phone_state_exists(env):
    truth, phone = run(env, "device/u1/network", {"up": False})

    assert truth["ui"]["offline"] is True
    assert phone["ui"]["offline"] is True
    assert phone["stale"] is False


def test_offline_phone_keeps_cached_plan_while_truth_changes(env):
    run(env, "alarm/fire", {"active": True})
    _, phone0 = run(env, "sensors/counter/EXIT_A", {"load": 0.1})
    run(env, "device/u1/network", {"up": False})
    truth, phone = run(env, "sensors/smoke/SC2", {"smoke": True, "temp": 70})
    assert phone["stale"] and phone["ui"]["offline"]
    assert phone["route"]["path"] == phone0["route"]["path"]       # plan en cache
    assert "SC2" not in truth["route"]["path"]                      # le serveur a déjà recalculé
    truth, phone = run(env, "device/u1/network", {"up": True})
    assert not phone["stale"] and phone["route"]["path"] == truth["route"]["path"]


def test_offline_phone_rejects_cached_route_from_another_confirmed_zone(env):
    w, _ = env
    run(env, "alarm/fire", {"active": True})
    run(env, "device/u1/network", {"up": False})
    w.user["node"] = "R1"
    _, phone = run(env, "user/u1/confirm", {"node": "R1"})

    assert phone["stale"]
    assert phone["position"]["confidence"] == 1.0
    assert phone["route"]["uncertain"] is True
    assert "aucun itinéraire hors-ligne" in phone["route"]["steps"][0]["text"].lower()
    assert any(message["rule"] == "R10" and "aucun itinéraire hors-ligne" in message["text"].lower()
               for message in phone["messages"])


def test_no_route_when_everything_blocked(env):
    run(env, "alarm/fire", {"active": True})
    for n in ("SB3", "SC3", "B3"):
        truth, _ = run(env, f"sensors/door/{n}", {"blocked": True})
    assert truth["status"] == "no_route"


def test_no_exit_route_falls_back_to_reachable_refuge(env):
    run(env, "alarm/fire", {"active": True})
    run(env, "sensors/smoke/C3", {"smoke": True, "temp": 80})
    run(env, "sensors/smoke/SC2", {"smoke": True, "temp": 80})
    run(env, "sensors/door/B1", {"blocked": True})
    run(env, "sensors/door/B2", {"blocked": True})
    truth, _ = run(env, "sensors/door/SB0", {"blocked": True})

    assert truth["status"] == "evacuation"
    assert truth["route"]["path"] == ["C3", "B3", "R3"]
    assert truth["assistance_required"] is True
    assert any("Aucune sortie sûre" in message["text"] for message in truth["messages"])


def test_no_exit_or_refuge_path_requests_assistance(env):
    run(env, "alarm/fire", {"active": True})
    run(env, "sensors/smoke/C3", {"smoke": True, "temp": 80})
    run(env, "sensors/smoke/SC2", {"smoke": True, "temp": 80})
    run(env, "sensors/door/B3", {"blocked": True})
    truth, _ = run(env, "sensors/door/SC3", {"blocked": True})

    assert truth["status"] == "no_route"
    assert truth["assistance_required"] is True
    assert any("zones enfumées ou bloquées" in message["text"] for message in truth["messages"])


def test_offline_and_beacons_down_phone_shows_generic_guidance(env):
    run(env, "alarm/fire", {"active": True})
    run(env, "device/u1/network", {"up": False})
    _, phone = run(env, "sensors/beacon/status", {"ok": False})
    assert phone["stale"] and phone["route"]["uncertain"]
    assert phone["ui"]["needs_confirm_position"]
    assert "passage enfumé ou bloqué" in phone["route"]["steps"][0]["text"].lower()
    assert sum(message["rule"] == "R5" for message in phone["messages"]) == 1


def test_simulator_uses_actual_position_and_never_advances_through_smoke(sim_client):
    sim_client.post("/api/sim/move", json={"node": "R1"})
    sim_client.post("/api/event", json={"topic": "alarm/fire", "payload": {"active": True}})
    sim_client.post("/api/event", json={"topic": "device/u1/network", "payload": {"up": False}})
    sim_client.post("/api/event", json={"topic": "sensors/beacon/status", "payload": {"ok": False}})
    sim_client.post("/api/sim/move", json={"node": "C3"})
    sim_client.post("/api/event", json={"topic": "sensors/smoke/C3", "payload": {"smoke": True, "temp": 80}})
    sim_client.post("/api/event", json={"topic": "sensors/smoke/SC2", "payload": {"smoke": True, "temp": 80}})

    state = sim_client.get("/api/state").json()
    assert state["sim"]["user"]["node"] == "C3"
    assert state["truth"]["position"]["node"] == "R1"
    assert state["phone"]["route"]["uncertain"] is True
    assert state["sim"]["route"]["path"][0] == "C3"
    assert state["sim"]["route"]["target"] == "EXIT_B"
    assert all(node not in state["truth"]["hazards"] for node in state["sim"]["route"]["path"][1:])

    previous = "C3"
    for _ in range(len(NODES)):
        state = sim_client.post("/api/sim/advance").json()
        current = state["sim"]["user"]["node"]
        assert current in [neighbor for neighbor, _, _ in ADJ.get(previous, [])]
        assert current not in state["truth"]["hazards"]
        assert current not in state["truth"]["blocked"]
        previous = current
        if state["sim"]["status"] != "evacuation":
            break
    else:
        pytest.fail("L'avancement automatique n'a pas terminé l'évacuation.")

    assert state["sim"]["status"] == "safe"
    assert state["sim"]["user"]["node"] == "EXIT_B"


def test_simulator_does_not_move_when_no_safe_route_exists(sim_client):
    sim_client.post("/api/event", json={"topic": "alarm/fire", "payload": {"active": True}})
    sim_client.post("/api/event", json={"topic": "sensors/smoke/C3", "payload": {"smoke": True, "temp": 80}})
    sim_client.post("/api/event", json={"topic": "sensors/smoke/SC2", "payload": {"smoke": True, "temp": 80}})
    sim_client.post("/api/event", json={"topic": "sensors/door/B3", "payload": {"blocked": True}})
    sim_client.post("/api/event", json={"topic": "sensors/door/SC3", "payload": {"blocked": True}})

    state = sim_client.post("/api/sim/advance").json()
    assert state["sim"]["status"] == "no_route"
    assert state["sim"]["advance_blocked_reason"] == "no_safe_route"
    assert state["sim"]["user"]["node"] == "C3"


def test_invalid_event_is_rejected_without_changing_context(sim_client):
    response = sim_client.post(
        "/api/event",
        json={"topic": "sensors/door/INCONNU", "payload": {"blocked": True}},
    )

    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"
    state = sim_client.get("/api/state")
    assert state.status_code == 200
    assert state.json()["sim"]["blocked"] == []


@pytest.mark.parametrize(
    "topic,payload",
    [
        ("sensors/counter/EXIT_A", {"load": 1.5}),
        ("device/u1/battery", {"level": 101}),
        ("user/u1/profile", {"mobility": "unknown"}),
        ("sensors/smoke/C3", {"smoke": "yes", "temp": 80}),
    ],
)
def test_invalid_event_payload_is_rejected(sim_client, topic, payload):
    response = sim_client.post("/api/event", json={"topic": topic, "payload": payload})

    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"
    assert sim_client.get("/api/state").status_code == 200


def test_unknown_event_topic_is_rejected(sim_client):
    response = sim_client.post(
        "/api/event",
        json={"topic": "sensors/unknown/C3", "payload": {"active": True}},
    )

    assert response.status_code == 422


def test_context_endpoint_exposes_dimensions_and_event_timestamps(sim_client):
    initial = sim_client.get("/api/context")
    assert initial.status_code == 200
    assert set(initial.json()["dimensions"]) == {"user", "platform", "environment"}
    assert initial.json()["dimensions"]["user"]["position"]["confidence"] == 0.9

    sim_client.post(
        "/api/event",
        json={"topic": "device/u1/battery", "payload": {"level": 12}},
    )
    context = sim_client.get("/api/context").json()
    battery = context["dimensions"]["platform"]["battery"]
    assert battery["value"] == 12
    assert battery["updated_at"] is not None
    assert context["history"][-1]["topic"] == "device/u1/battery"


def test_scenarios_are_loaded_from_json_and_replay_through_validated_events(sim_client):
    scenarios = sim_client.get("/api/scenarios")
    assert scenarios.status_code == 200
    assert [scenario["id"] for scenario in scenarios.json()] == [
        "s1", "s2", "s3", "s4", "s5", "s6", "s7",
    ]

    state = sim_client.post(
        "/api/sim/scenarios/s2/replay",
        json={"delay_ms": 0},
    )
    assert state.status_code == 200
    assert state.json()["sim"]["user"]["node"] == "B2"
    assert state.json()["sim"]["route"]["path"] == ["B2", "R2"]


@pytest.mark.parametrize(
    "scenario_id,expected_status,expected_target",
    [
        ("s1", "evacuation", "EXIT_B"),
        ("s2", "evacuation", "R2"),
        ("s3", "evacuation", "EXIT_B"),
        ("s4", "evacuation", "not_EXIT_C"),
        ("s5", "evacuation", "R3"),
        ("s6", "no_route", None),
    ],
)
def test_each_json_scenario_replays_to_its_expected_outcome(
    sim_client, scenario_id, expected_status, expected_target
):
    response = sim_client.post(
        f"/api/sim/scenarios/{scenario_id}/replay",
        json={"delay_ms": 0},
    )

    assert response.status_code == 200
    simulation = response.json()["sim"]
    assert simulation["status"] == expected_status
    if expected_target == "not_EXIT_C":
        assert simulation["route"]["target"] != "EXIT_C"
    elif expected_target is not None:
        assert simulation["route"]["target"] == expected_target


def test_scenario_replay_rejects_unknown_scenario(sim_client):
    response = sim_client.post(
        "/api/sim/scenarios/s8/replay",
        json={"delay_ms": 0},
    )

    assert response.status_code == 404
    assert response.json()["error"] == "http_error"


def test_s7_replays_chronology_and_restores_network(sim_client):
    response = sim_client.post(
        "/api/sim/scenarios/s7/replay",
        json={"delay_ms": 0},
    )

    assert response.status_code == 200
    simulation = response.json()["sim"]
    assert simulation["user"]["node"] == "B3"
    assert simulation["smoke"] == {"SC2": 75, "C3": 80}
    assert simulation["exit_load"]["EXIT_B"] == 0.92
    assert simulation["beacons_ok"] is False
    assert simulation["network_up"] is True


def test_optional_detailed_guidance_requires_acceptance_and_can_be_cancelled(sim_client):
    proposed = sim_client.post(
        "/api/event",
        json={"topic": "user/u1/profile", "payload": {"familiar": False}},
    )
    assert proposed.json()["phone"]["adaptation"]["status"] == "pending"
    assert proposed.json()["phone"]["ui"]["detail"] == "short"

    accepted = sim_client.post("/api/adaptation", json={"action": "accept"})
    assert accepted.status_code == 200
    assert accepted.json()["phone"]["adaptation"]["status"] == "accepted"
    assert accepted.json()["phone"]["ui"]["detail"] == "detailed"

    alarm = sim_client.post(
        "/api/event",
        json={"topic": "alarm/fire", "payload": {"active": True}},
    ).json()
    assert alarm["phone"]["route"]["steps"][-1]["text"].startswith("Suivez les panneaux")

    cancelled = sim_client.post("/api/adaptation", json={"action": "cancel"})
    assert cancelled.status_code == 200
    assert cancelled.json()["phone"]["adaptation"]["status"] == "cancelled"
    assert cancelled.json()["phone"]["ui"]["detail"] == "short"


def test_optional_guidance_can_be_refused_and_invalid_transition_is_reported(sim_client):
    sim_client.post(
        "/api/event",
        json={"topic": "user/u1/profile", "payload": {"familiar": False}},
    )
    refused = sim_client.post("/api/adaptation", json={"action": "refuse"})
    assert refused.status_code == 200
    assert refused.json()["phone"]["adaptation"]["status"] == "refused"

    invalid_transition = sim_client.post(
        "/api/adaptation",
        json={"action": "cancel"},
    )
    assert invalid_transition.status_code == 409
    assert invalid_transition.json()["error"] == "http_error"


def test_ble_wifi_position_conflict_requests_confirmation_without_false_certainty(sim_client):
    sim_client.post(
        "/api/event",
        json={"topic": "alarm/fire", "payload": {"active": True}},
    )
    sim_client.post(
        "/api/event",
        json={
            "topic": "user/u1/position",
            "payload": {"beacon": "BLE-C3", "rssi": -60},
        },
    )
    state = sim_client.post(
        "/api/event",
        json={
            "topic": "user/u1/position/wifi",
            "payload": {"node": "A2", "confidence": 0.8},
        },
    ).json()

    assert state["truth"]["position"]["certain"] is False
    assert state["truth"]["ui"]["needs_confirm_position"] is True
    assert state["truth"]["position"]["confidence"] < 0.5
    assert state["truth"]["route"]["uncertain"] is True
    assert any("BLE et Wi-Fi se contredisent" in message["text"]
               for message in state["truth"]["messages"])
    context_position = sim_client.get("/api/context").json()["dimensions"]["user"]["position"]
    assert context_position["conflict"] is True
    assert context_position["source"] == "conflict"

    confirmed = sim_client.post(
        "/api/event",
        json={"topic": "user/u1/confirm", "payload": {"node": "B2"}},
    ).json()
    assert confirmed["truth"]["position"]["node"] == "B2"
    assert confirmed["truth"]["position"]["certain"] is True


def test_matching_ble_wifi_positions_keep_confidence_and_unknown_wifi_node_is_rejected(sim_client):
    sim_client.post(
        "/api/event",
        json={
            "topic": "user/u1/position",
            "payload": {"beacon": "BLE-C3", "rssi": -60},
        },
    )
    matching = sim_client.post(
        "/api/event",
        json={
            "topic": "user/u1/position/wifi",
            "payload": {"node": "C3", "confidence": 0.8},
        },
    ).json()
    assert matching["truth"]["position"]["certain"] is True
    assert matching["truth"]["position"]["confidence"] == 0.9

    invalid = sim_client.post(
        "/api/event",
        json={
            "topic": "user/u1/position/wifi",
            "payload": {"node": "UNKNOWN", "confidence": 0.8},
        },
    )
    assert invalid.status_code == 422
    assert sim_client.get("/api/context").json()["dimensions"]["user"]["position"]["node"] == "C3"


def test_temperature_threshold_avoids_false_alarm_but_detects_missing_smoke_flag(sim_client):
    at_threshold = sim_client.post(
        "/api/event",
        json={
            "topic": "sensors/smoke/C3",
            "payload": {"smoke": False, "temp": 60},
        },
    ).json()
    assert at_threshold["truth"]["status"] == "normal"
    assert "C3" not in at_threshold["truth"]["hazards"]

    over_threshold = sim_client.post(
        "/api/event",
        json={
            "topic": "sensors/smoke/C3",
            "payload": {"smoke": False, "temp": 61},
        },
    ).json()
    assert over_threshold["truth"]["status"] == "evacuation"
    assert "C3" in over_threshold["truth"]["hazards"]


def test_uncertain_pmr_guidance_does_not_send_user_down_stairs(env):
    w, _ = env
    w.user["mobility"] = "pmr"
    run(env, "alarm/fire", {"active": True})
    truth, _ = run(env, "sensors/beacon/status", {"ok": False})
    guidance = truth["route"]["steps"][0]["text"].lower()
    assert "escalier" in guidance and "refuge" in guidance
