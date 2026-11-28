"""Tests des règles ECA (mêmes cas que la section « Vérifier une adaptation » du cours)."""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from fastapi.testclient import TestClient
from app.bus import EventBus, topic_match
from app.building import ADJ, EXITS, NODES
from app.world import World, ContextManager
from app.rules import evaluate, phone_view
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
    w, _ = env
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


def test_offline_phone_keeps_cached_plan_while_truth_changes(env):
    w, _ = env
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
    w, _ = env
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


def test_uncertain_pmr_guidance_does_not_send_user_down_stairs(env):
    w, _ = env
    w.user["mobility"] = "pmr"
    run(env, "alarm/fire", {"active": True})
    truth, _ = run(env, "sensors/beacon/status", {"ok": False})
    guidance = truth["route"]["steps"][0]["text"].lower()
    assert "escalier" in guidance and "refuge" in guidance
