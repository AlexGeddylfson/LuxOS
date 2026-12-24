"""LuxOS's rules that keep Blender off the graphics card while the AI model holds it: the launcher,
Blender's startup script and the MCP bridge. Stand-ins for bpy and the MCP server; nothing here
starts Blender or touches the card. Run: python3 -m pytest apps/luxos-extras/blender/tests"""
import importlib.util
import json
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent


class Scene(dict):
    def __init__(self, engine):
        super().__init__()
        self.render = types.SimpleNamespace(engine=engine)
        self.cycles = types.SimpleNamespace(device="GPU")


def blender(tmp_path, monkeypatch, scenes, shading="MATERIAL"):
    space = types.SimpleNamespace(type="VIEW_3D", shading=types.SimpleNamespace(type=shading))
    window = types.SimpleNamespace(screen=types.SimpleNamespace(areas=[types.SimpleNamespace(type="VIEW_3D", spaces=[space])]))
    bpy = types.ModuleType("bpy")
    bpy.data = types.SimpleNamespace(scenes=scenes, objects=[], is_dirty=False, filepath="")
    bpy.context = types.SimpleNamespace(window_manager=types.SimpleNamespace(windows=[window]),
                                        preferences=types.SimpleNamespace(addons={}))
    bpy.app = types.SimpleNamespace(background=False, handlers=types.SimpleNamespace(
        persistent=lambda f: f, load_post=[], render_init=[], depsgraph_update_post=[], save_post=[]),
        timers=types.SimpleNamespace(register=lambda *a, **k: None))
    bpy.utils = types.SimpleNamespace(user_resource=lambda *a, **k: str(tmp_path))
    bpy.ops = types.SimpleNamespace()
    monkeypatch.setitem(sys.modules, "bpy", bpy)
    monkeypatch.setitem(sys.modules, "addon_utils", types.ModuleType("addon_utils"))
    monkeypatch.delenv("LUXOS_BLENDER_SOFTWARE", raising=False)
    spec = importlib.util.spec_from_file_location("guard", HERE / "luxos_blender_mcp.py")
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    return guard, space


def bridge(monkeypatch, tmp_path, lent=False, mode="ai"):
    tmp_path.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location("bridge", HERE / "luxos_bridge.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    monkeypatch.setattr(b, "LENT", str(tmp_path / "lent"))
    monkeypatch.setattr(b, "MODE", str(tmp_path / "mode.json"))
    (tmp_path / "mode.json").write_text(json.dumps({"mode": mode}))
    if lent:
        (tmp_path / "lent").write_text("luxos-gpu-render start")
    return b


def server_saying(engine_said, sent):
    return types.SimpleNamespace(
        _run_script=lambda script, args: sent.append(args) or {"mode": "viewport"},
        _look_caption=lambda info: "A view.",
        get_blender_connection=lambda: types.SimpleNamespace(send_command=lambda *a, **k: {"result": engine_said}))


# ---- Blender's startup script

def test_eevee_goes_while_the_model_holds_the_card_and_comes_back(tmp_path, monkeypatch):
    a, b = Scene("BLENDER_EEVEE_NEXT"), Scene("CYCLES")
    guard, space = blender(tmp_path, monkeypatch, [a, b])
    on = [True]
    monkeypatch.setattr(guard, "_model_on_gpu", lambda: on[0])
    guard._keep_the_card_safe()
    assert (a.render.engine, a["luxos_engine"], b.render.engine) == ("CYCLES", "BLENDER_EEVEE_NEXT", "CYCLES")
    assert "luxos_engine" not in b and space.shading.type == "SOLID"
    on[0] = False
    guard._keep_the_card_safe()
    assert a.render.engine == "BLENDER_EEVEE_NEXT" and "luxos_engine" not in a


def test_nothing_changes_when_the_card_is_free(tmp_path, monkeypatch):
    a = Scene("BLENDER_EEVEE_NEXT")
    guard, space = blender(tmp_path, monkeypatch, [a])
    monkeypatch.setattr(guard, "_model_on_gpu", lambda: False)
    guard._keep_the_card_safe()
    guard._watch_the_card()
    assert a.render.engine == "BLENDER_EEVEE_NEXT" and space.shading.type == "MATERIAL"


def test_a_software_blender_keeps_eevee_and_material_views(tmp_path, monkeypatch):
    a = Scene("BLENDER_EEVEE_NEXT")
    guard, space = blender(tmp_path, monkeypatch, [a])
    monkeypatch.setattr(guard, "_model_on_gpu", lambda: True)
    monkeypatch.setenv("LUXOS_BLENDER_SOFTWARE", "1")
    guard._keep_the_card_safe()
    assert a.render.engine == "BLENDER_EEVEE_NEXT" and space.shading.type == "MATERIAL"
    monkeypatch.delenv("LUXOS_BLENDER_SOFTWARE")
    guard._keep_the_card_safe()
    assert a.render.engine == "CYCLES" and space.shading.type == "SOLID"


def test_the_timer_survives_a_problem(tmp_path, monkeypatch):
    guard, _ = blender(tmp_path, monkeypatch, [])
    monkeypatch.setattr(guard, "_keep_the_card_safe", lambda: 1 / 0)
    assert guard._watch_the_card() == 1.0


# ---- the MCP bridge

def test_material_and_eevee_looks_are_drawn_solid_on_the_card(monkeypatch, tmp_path):
    b = bridge(monkeypatch, tmp_path)
    args, why = b.guarded({"mode": "angles", "shading": "material"}, lambda: "BLENDER_EEVEE_NEXT")
    assert args["shading"] == "solid" and "look_on_gpu" in why
    args, why = b.guarded({"mode": "viewport"}, lambda: "BLENDER_EEVEE_NEXT")
    assert args["shading"] == "solid" and "EEVEE" in why
    assert b.guarded({"shading": "rendered"}, lambda: "CYCLES") == ({"shading": "rendered"}, None)
    assert b.guarded({"shading": "rendered"}, lambda: 1 / 0)[0]["shading"] == "solid"       # can't tell: safe
    assert b.guarded({"shading": "material"}, lambda: 1 / 0)[0]["shading"] == "solid"
    assert b.guarded({"shading": "wireframe"}, None) == ({"shading": "wireframe"}, None)
    assert b.guarded({"image": "Render Result", "shading": "material"}, None)[1] is None


def test_the_bridge_leaves_a_software_blender_alone(monkeypatch, tmp_path):
    b = bridge(monkeypatch, tmp_path)
    for shading in ("material", "rendered"):
        assert b.guarded({"shading": shading}, lambda: "SOFTWARE BLENDER_EEVEE_NEXT") == ({"shading": shading}, None)


def test_looks_are_left_alone_when_the_card_is_free(monkeypatch, tmp_path):
    for b in (bridge(monkeypatch, tmp_path / "lent", lent=True), bridge(monkeypatch, tmp_path / "game", mode="gaming")):
        assert b.guarded({"shading": "material"}, None) == ({"shading": "material"}, None)


def test_what_blender_says_reaches_the_rule_and_the_note_the_caption(monkeypatch, tmp_path):
    b = bridge(monkeypatch, tmp_path)
    for said, expect in (("ENGINE=SOFTWARE-BLENDER_EEVEE_NEXT\n", "material"), ("ENGINE=BLENDER_EEVEE_NEXT\n", "solid")):
        sent = []
        server = server_saying(said, sent)
        b.install(server, types.SimpleNamespace(LOOK="LOOK"))
        info = server._run_script("LOOK", {"shading": "material"})
        assert sent[-1]["shading"] == expect
        assert server._look_caption(info).startswith("A view. LuxOS drew this") == (expect == "solid")
        server._run_script("OTHER", {"shading": "material"})
        assert sent[-1]["shading"] == "material"


# ---- the launcher

def launcher(tmp_path, lent=False, mode=None):
    text = (HERE / "blender-run").read_text()
    text = text.replace("/run/luxos/lent", str(tmp_path / "lent")).replace("/run/luxos/mode.json", str(tmp_path / "mode.json"))
    text = text.replace("REAL=/var/lib/luxos/extras/blender/blender/blender", "REAL=/usr/bin/env")
    (tmp_path / "run").write_text(text)
    if lent:
        (tmp_path / "lent").write_text("x start")
    if mode:
        (tmp_path / "mode.json").write_text(json.dumps({"mode": mode}))
    env = {"PATH": os.environ["PATH"], "LUXOS_BLENDER_SOFTWARE": "1"}     # what a parent left is not trusted
    out = subprocess.run(["sh", str(tmp_path / "run")], capture_output=True, text=True, env=env).stdout
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def test_the_launcher_keeps_blender_off_the_card_while_the_model_holds_it(tmp_path):
    env = launcher(tmp_path, mode="ai")
    assert env["LUXOS_BLENDER_SOFTWARE"] == "1" and env["CUDA_VISIBLE_DEVICES"] == ""
    assert env["VK_DRIVER_FILES"].endswith("lvp_icd.json") and env["__EGL_VENDOR_LIBRARY_FILENAMES"].endswith("50_mesa.json")


@pytest.mark.parametrize("how", [{"lent": True, "mode": "ai"}, {"mode": "gaming"}])
def test_the_launcher_gives_blender_the_card_when_the_model_is_off_it(tmp_path, how):
    env = launcher(tmp_path, **how)
    assert "LUXOS_BLENDER_SOFTWARE" not in env and "CUDA_VISIBLE_DEVICES" not in env
