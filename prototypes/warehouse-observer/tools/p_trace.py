"""Generate and play executions of the students' unchanged P model."""
import argparse
from datetime import datetime
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from warehouse_observer.p_trace import convert, coordinates, write_html

CASES = {"normal": ("tcHumanAdaptation", "One completed schedule; zero checker bugs. This is not exhaustive verification."),
         "normal-seed2": ("tcHumanAdaptation", "One completed schedule with seed 2; zero checker bugs."),
         "normal-seed3": ("tcHumanAdaptation", "One completed schedule with seed 3; zero checker bugs."),
         "unsafe": ("tcNaiveAdaptation", "Intended counterexample: human access without waiting for evacuation."),
         "fairness": ("tcE3FairnessRegulation", "Counterexample of the students' regulation fairness monitor.")}


def verify_model():
    provenance = json.loads((ROOT / "p_trace/provenance.json").read_text())
    for name, expected in provenance["model_files_sha256"].items():
        if hashlib.sha256((ROOT / "p_trace/model" / name).read_bytes()).hexdigest() != expected:
            raise ValueError("The bundled student source changed: " + name)
    return provenance


def command(args, cwd, output, timeout=180, counterexample=False):
    with output.open("w", encoding="utf-8") as stream:
        process = subprocess.run(args, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
    if process.returncode and not (counterexample and process.returncode == 1):
        raise RuntimeError("Command failed; inspect " + str(output))


def generate():
    provenance = verify_model()
    version = subprocess.check_output(["p", "--version"], text=True).strip()
    if "3.1.0.0" not in version:
        raise ValueError("Recorded pipeline requires P 3.1.0.0")
    work = ROOT / "artifacts/p-trace-builds" / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8])
    work.mkdir(parents=True)
    command(["p", "compile", "--pproj", str(ROOT / "p_trace/model/WarehouseFleet.pproj"),
             "--outdir", str(work / "generated")], ROOT / "p_trace/model", work / "compile.txt")
    dlls = list((work / "generated").rglob("WarehouseFleet.dll"))
    dlls = [p for p in dlls if "ref" not in p.parts and "obj" not in p.parts]
    if len(dlls) != 1:
        raise ValueError("Expected one compiled model DLL: " + str(dlls))
    for name, (testcase, interpretation) in CASES.items():
        folder = ROOT / "p_trace/examples" / name
        folder.mkdir(parents=True, exist_ok=True)
        out = work / name
        normal = name.startswith("normal")
        seed = name[-1] if name.startswith("normal-seed") else "1"
        args = ["p", "check", str(dlls[0]), "--testcase", testcase, "--seed", seed,
                "--schedules", "1" if normal else "100", "--outdir", str(out)]
        if normal:
            args.append("--verbose")
        command(args, ROOT, folder / "checker.txt", timeout=60, counterexample=not normal)
        summary, = out.rglob("*pchecker_summary.txt")
        summary_text = summary.read_text()
        expected_bugs = "bugs:0" if normal else "bugs:1"
        if expected_bugs not in summary_text.splitlines():
            raise ValueError("Unexpected checker outcome: " + summary_text)
        raw, = out.rglob("*verbose.trace.json" if normal else "*_0_0.trace.json")
        shutil.copyfile(raw, folder / "raw.trace.json")
        shutil.copyfile(summary, folder / "checker-summary.txt")
        for schedule in out.rglob("*.schedule"):
            shutil.copyfile(schedule, folder / "original.schedule")
        meta = {"testcase": testcase, "result": interpretation, "p_version": version,
                "student_commit": provenance["student_commit"], "student_repository": provenance["student_repository"],
                "generated_at": datetime.now().isoformat(timespec="seconds"), "seed": int(seed), "checker_command": args,
                "checker_summary": summary_text, "source_files_sha256": provenance["model_files_sha256"]}
        data = convert(folder / "raw.trace.json", meta)
        (folder / "timeline.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        write_html(data, folder / "index.html")
        print(name, len(data["frames"]), "domain frames from", data["metadata"]["rawRecords"], "raw records", flush=True)
    verify_model()
    return work


def play_coppelia(data, args):
    from run_all import start_coppelia
    output = ROOT / "artifacts/p-trace-playback" / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8])
    output.mkdir(parents=True)
    start_coppelia(args, output)
    from warehouse_observer.backends import CoppeliaBackend
    from live_scene_check import capture
    backend = CoppeliaBackend(args.host, args.port, start=False)
    scene, sim = backend.scene, backend.sim
    for name in ("V1Open", "V2Preparing", "V2Active"):
        scene.visible(scene.handles[name], False)
    previous = {int(rid): coordinates(robot) for rid, robot in data["frames"][0]["state"]["robots"].items()}
    previous["human"] = (2, 2)
    for entity, xy in previous.items():
        backend.set_position(entity, xy)
    capture(backend, output / "initial.png")
    backend.start()
    sim.setObjectInt32Param(scene.handles["OverviewCamera"], sim.objintparam_visibility_layer, 0)
    title = sim.getObject(backend.ROOT + "/Title")
    scene.visible(title, False)
    heading, colour = {"normal": ("NORMAL P EXECUTION", (.05, .4, .2)),
                       "unsafe": ("UNSAFE P COUNTEREXAMPLE", (.8, .06, .05)),
                       "fairness": ("FAIRNESS P COUNTEREXAMPLE", (.65, .3, .02))}["normal" if args.case.startswith("normal") else args.case]
    scene.label("PTraceTitle", heading, (-.4, 2.45), .20, colour)
    label = sim.getObject(backend.ROOT + "/PTraceMode", {"noError": True})
    if label == -1:
        label = scene.label("PTraceMode", "P TRACE   " + args.case.upper() + "   DISPLAY TIME IS ILLUSTRATIVE", (2, -2.55), .13, colour)
    scene.visible(label, True)
    captured = False
    try:
        for frame in data["frames"]:
            state = frame["state"]
            targets = {int(rid): coordinates(robot, previous[int(rid)]) for rid, robot in state["robots"].items()}
            targets["human"] = (2, 0) if state["human"] == "inside" else (2, 2)
            for zone, version in enumerate(state["zoneVersions"]):
                from warehouse_observer.scene import ZONE_COLOURS
                sim.setShapeColor(scene.handles["Zone" + str(zone)], None, sim.colorcomponent_ambient_diffuse,
                                  [0.92, .25, .24] if zone == 1 and version else list(ZONE_COLOURS[zone]))
            steps = max(1, math.ceil(args.step_seconds / backend.dt))
            for step in range(1, steps + 1):
                f = step / steps
                for entity, target in targets.items():
                    old = previous[entity]
                    backend.set_position(entity, tuple(a + (b - a) * f for a, b in zip(old, target)))
                backend.step()
            previous = targets
            if not captured and state["human"] == "inside":
                capture(backend, output / "human-in-zone1.png")
                captured = True
        capture(backend, output / "end-of-trace.png")
    finally:
        backend.close()
    # Stopping CoppeliaSim resets object positions. Preserve the last source
    # snapshot as a static illustration without adding any model events.
    deadline = time.monotonic() + 5
    while sim.getSimulationState() != sim.simulation_stopped and time.monotonic() < deadline:
        time.sleep(.05)
    if sim.getSimulationState() == sim.simulation_stopped:
        for entity, xy in previous.items():
            backend.set_position(entity, xy)
        for zone, version in enumerate(state["zoneVersions"]):
            sim.setShapeColor(scene.handles["Zone" + str(zone)], None, sim.colorcomponent_ambient_diffuse,
                              [0.92, .25, .24] if zone == 1 and version else list(ZONE_COLOURS[zone]))
        remaining_label = sim.getObject(backend.ROOT + "/PTraceMode", {"noError": True})
        if remaining_label != -1:
            scene.visible(remaining_label, False)
    record = {"case": args.case, "source_trace_sha256": data["metadata"]["rawTraceSha256"],
        "frames": len(data["frames"]), "last_source_record": data["frames"][-1]["sourceIndex"],
        "logical_tick": data["frames"][-1]["state"]["tick"], "assertion": data["frames"][-1]["state"]["assertion"],
        "interpretation": "Visualization of one P execution; no runtime safety verdict on interpolated movement."}
    (output / "playback.json").write_text(json.dumps(record, indent=2) + "\n")
    for src, dest in (("human-in-zone1.png", "native-human.png"), ("end-of-trace.png", "native-end.png")):
        if (output / src).exists():
            shutil.copyfile(output / src, ROOT / "p_trace/examples" / args.case / dest)
    print("CoppeliaSim trace playback:", output)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--case", choices=CASES, default="normal")
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--coppelia", action="store_true")
    parser.add_argument("--batch", action="store_true", help="Execute all five trace examples in sequence")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=23003)
    parser.add_argument("--coppelia-path")
    parser.add_argument("--startup-timeout", type=float, default=60)
    parser.add_argument("--step-seconds", type=float, default=.35)
    args = parser.parse_args()
    if not math.isfinite(args.step_seconds) or args.step_seconds <= 0 or not 1 <= args.port <= 65535:
        parser.error("Use a positive display duration and a valid TCP port")
    verify_model()
    if args.rebuild:
        print("Build evidence:", generate())
    if args.coppelia:
        from run_all import coppelia_python
        setup = ROOT / "artifacts/p-trace-client-setup"
        setup.mkdir(parents=True, exist_ok=True)
        python = coppelia_python(setup, False)
        if Path(python).resolve() != Path(sys.executable).resolve():
            child_args = [arg for arg in sys.argv[1:] if arg not in ("--rebuild", "--open")]
            if args.open:
                page = ROOT / "p_trace/index.html" if args.batch else ROOT / "p_trace/examples" / args.case / "index.html"
                webbrowser.open(page.as_uri())
            return subprocess.run([python, __file__, *child_args], cwd=ROOT).returncode
    if args.batch:
        results = []
        for name in CASES:
            args.case = name
            folder = ROOT / "p_trace/examples" / name
            data = json.loads((folder / "timeline.json").read_text())
            if data != convert(folder / "raw.trace.json", data["metadata"]):
                raise ValueError("Timeline differs from original P trace: " + name)
            code = play_coppelia(data, args) if args.coppelia else 0
            results.append({"case": name, "seed": data["metadata"].get("seed"), "frames": len(data["frames"]),
                "playback_exit": code, "assertion": data["frames"][-1]["state"]["assertion"],
                "checker_summary": data["metadata"]["checker_summary"]})
            print("Completed:", name, flush=True)
            if code: break
        result_path = ROOT / "p_trace/batch-results.json"
        result_path.write_text(json.dumps({"executed_at": datetime.now().isoformat(), "coppelia": args.coppelia,
            "student_commit": verify_model()["student_commit"], "runs": results}, indent=2) + "\n")
        if args.open: webbrowser.open((ROOT / "p_trace/index.html").as_uri())
        print("Batch results:", result_path)
        return int(any(r["playback_exit"] for r in results))
    folder = ROOT / "p_trace/examples" / args.case
    data = json.loads((folder / "timeline.json").read_text())
    if data["metadata"]["rawTraceSha256"] != hashlib.sha256((folder / "raw.trace.json").read_bytes()).hexdigest():
        raise ValueError("The source trace differs from this timeline; regenerate it")
    # Also reject a hand-edited timeline; all snapshots must be reproducible.
    if convert(folder / "raw.trace.json", data["metadata"]) != data:
        raise ValueError("Timeline is not the deterministic conversion of its raw P trace")
    print("Model:", data["metadata"]["student_commit"], "Case:", args.case)
    print("Viewer:", folder / "index.html")
    if args.open:
        webbrowser.open((folder / "index.html").as_uri())
    if args.coppelia:
        return play_coppelia(data, args)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print("P trace pipeline failed:", exc, file=sys.stderr)
        raise SystemExit(2)
