"""Live CoppeliaSim QA with native rendered evidence, not a mock scene.

Run with the project-local CoppeliaSim client environment while a stopped
simulator is available. Exports an inspectable initial scene and PNG images.
"""
import argparse
from datetime import datetime
import json
import math
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from warehouse_observer.backends import CoppeliaBackend
from warehouse_observer.controller import Simulation
from warehouse_observer.events import EventLog
from warehouse_observer.geometry import STATIONS, ZONE_CENTRES
from warehouse_observer.observe import check_log, read_log
from warehouse_observer.scene import VERSION


def capture(backend, filename):
    sim = backend.sim
    sensor = sim.getObject(backend.ROOT + "/EvidenceView", {"noError": True})
    if sensor == -1:
        sensor = sim.createVisionSensor(1 + 2 + 4 + 64 + 128, [1280, 800, 0, 0],
                                       [.05, 100, math.pi / 3, .01, 0, 0, .94, .95, .97, 0, 0])
        sim.setObjectAlias(sensor, "EvidenceView")
        sim.setObjectParent(sensor, backend.scene.root, True)
        sim.setObjectInt32Param(sensor, sim.objintparam_visibility_layer, 0)
    sim.setObjectMatrix(sensor, sim.getObjectMatrix(backend.scene.handles["OverviewCamera"], sim.handle_world),
                        sim.handle_world)
    sim.handleVisionSensor(sensor)
    pixels, resolution = sim.getVisionSensorImg(sensor)
    sim.saveImage(pixels, resolution, 0, str(filename.resolve()), -1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=23000)
    parser.add_argument("--output-root", type=Path, default=ROOT / "artifacts/live-scene-checks")
    args = parser.parse_args()
    output = args.output_root.resolve() / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8])
    output.mkdir(parents=True)
    backend = CoppeliaBackend(args.host, args.port, playback_speed=1, start=False)
    sim = backend.sim
    for zone, x in enumerate(ZONE_CENTRES):
        actual = sim.getObjectPosition(backend.scene.handles["Zone" + str(zone)], sim.handle_world)
        assert abs(actual[0] - x) < 1e-6 and abs(actual[1]) < 1e-6, (zone, actual)
    for robot, position in STATIONS.items():
        assert all(abs(a - b) < 1e-6 for a, b in zip(backend.position(robot), position))
    # Inspectable before pressing Play. The external Python controller is still
    # required to run this saved scene; there is no hidden model inside the TTT.
    capture(backend, output / "initial.png")
    if VERSION == "SceneReadyV3AGV":
        camera = backend.scene.handles["OverviewCamera"]
        overview = sim.getObjectMatrix(camera, sim.handle_world)
        parts = sim.getObjectsInTree(backend.handles[1], sim.sceneobject_shape, 0)
        sim.cameraFitToView(0, parts, 1, 0.75)
        capture(backend, output / "agv-detail.png")
        sim.setObjectMatrix(camera, overview, sim.handle_world)
    sim.saveScene(str(output / "warehouse-fleet.ttt"))
    original_display = backend.display_event
    captured_human = False

    def display(event, payload):
        nonlocal captured_human
        original_display(event, payload)
        if event == "TICK" and payload["tick"] == 11:
            position = backend.position("human")
            assert abs(position[0] - 2) < 1e-6 and abs(position[1]) < 1e-6, position
            assert backend.scene.last_status == "active"
            capture(backend, output / "human-in-zone1.png")
            captured_human = True

    backend.display_event = display
    backend.start()
    Simulation(backend, EventLog(output / "events.jsonl", run_id=output.name)).run()
    reference = check_log(output / "events.jsonl")
    assert reference["status"] == "complete", reference
    assert captured_human, "Human-in-zone evidence was not produced"
    rows = read_log(output / "events.jsonl")
    entered = next(row for row in rows if row["event"] == "HUMAN_ENTERED")
    committed = next(row for row in rows if row["event"] == "NORM_COMMITTED" and row["closed"])
    assert committed["seq"] < entered["seq"]
    assert any(row["event"] == "BAY_ENTERED" for row in rows)
    monitors = {}
    for spec, expected in (("safety", 0), ("regulation", 1), ("traffic", 1)):
        result = subprocess.run(["java", "-jar", str(ROOT / "dist/warehouse-observer-0.1.0.jar"),
                                 str(output / "events.jsonl"), spec], capture_output=True, text=True, timeout=60)
        (output / ("pobserve-" + spec + ".txt")).write_text(result.stdout + result.stderr, encoding="utf-8")
        assert result.returncode == expected, (spec, result.stdout, result.stderr)
        monitors[spec] = result.returncode
    record = {"status": "pass", "output": str(output), "reference": reference,
              "pobserve_exit_codes": monitors, "human_present_at_tick": 11,
              "scene_version": VERSION, "rendering": "Native CoppeliaSim vision sensor"}
    (output / "result.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
