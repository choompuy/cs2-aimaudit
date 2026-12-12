from types import SimpleNamespace

import server.viewmodels.replay as replay_vm


def test_replay_payload_adapter_builds_language_and_color_contract(monkeypatch):
    demo = SimpleNamespace(
        round_windows={1: (100, 200)}, tickrate=64,
        header={"map_name": "de_mirage"}, names={},
        side_at=lambda _round, _sid: "CT",
    )
    raw = {
        "t0": 100, "t1": 200, "start": 100, "step": 1, "tickrate": 64,
        "round": 1, "frames": {}, "keys": [], "shots": [], "kills": [],
        "hits": [], "kd0": {}, "nades": {}, "round_s": None, "info": {},
    }
    monkeypatch.setattr(replay_vm.core, "round_replay_data", lambda *_args: raw.copy())
    monkeypatch.setattr(replay_vm.core, "round_outcomes", lambda _demo: {1: {"winner": "CT", "reason": "elim"}})
    monkeypatch.setattr(replay_vm.core, "build_duels", lambda *_args: [])
    monkeypatch.setattr(replay_vm.core, "round_duels", lambda *_args: [
        {"a": 100, "b": 120, "tick": 110, "killer": "killer", "victim": "victim"},
    ])
    monkeypatch.setattr(replay_vm.core, "load_radar", lambda _name: None)
    payload = replay_vm.build_replay_payload(
        demo, 1, lang="ru", selected_tick=110, selected_victim="victim",
    )
    assert payload["round"] == 1
    assert payload["out"]["win"] == "CT"
    assert payload["sel"] == 0
    assert payload["lab"]["play"]
    assert payload["col"]["ct"]
    assert payload["wlab"]["ak47"]


def test_replay_payload_adapter_runs_against_fake_demo(demo):
    from server.viewmodels.replay import build_replay_payload

    if not demo.round_windows:
        return
    payload = build_replay_payload(demo, min(demo.round_windows), lang="en")
    assert payload["round"] == min(demo.round_windows)
    assert "players" in payload and "rounds" in payload
