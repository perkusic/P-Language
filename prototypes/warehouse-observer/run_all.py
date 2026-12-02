"""One-command simulation, reference observation and actual PObserve execution.

No global package installs. Existing CoppeliaSim applications are never closed.
Run from any directory: paths are resolved relative to this file.
"""
import argparse
from datetime import datetime
import hashlib
import html
import json
import math
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import uuid
import webbrowser

ROOT = Path(__file__).resolve().parent


class LaunchError(RuntimeError):
    pass


def executable(name):
    path = Path(name).expanduser()
    found = str(path.resolve()) if path.is_file() else shutil.which(name)
    if not found:
        raise LaunchError(f"Cannot find {name!r}. Install it or supply its executable path.")
    return found


def run_step(command, directory, output, timeout=300):
    """Capture process output without a shell; reject shell command interpolation."""
    started = time.monotonic()
    with output.open("w", encoding="utf-8") as stream:
        try:
            process = subprocess.run(command, cwd=directory, stdout=stream,
                                     stderr=subprocess.STDOUT, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise LaunchError(f"Process exceeded {timeout}s. Details: {output.name}") from exc
        except OSError as exc:
            raise LaunchError(f"Could not run {command[0]}: {exc}") from exc
    return {"exit": process.returncode, "seconds": round(time.monotonic() - started, 3),
            "log": output.name}


def port_open(host, port):
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def find_coppelia(explicit=None):
    if explicit:
        return executable(explicit)
    found = shutil.which("coppeliaSim") or shutil.which("coppeliaSim.exe")
    if found:
        return found
    candidates = []
    configured = os.environ.get("COPPELIASIM_ROOT_DIR")
    if configured:
        candidates.extend(Path(configured) / p for p in ("coppeliaSim.exe", "coppeliaSim.sh", "coppeliaSim"))
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(variable)
        if not base:
            continue
        for pattern in ("CoppeliaRobotics/*/coppeliaSim.exe", "CoppeliaSim*/coppeliaSim.exe",
                        "Programs/CoppeliaRobotics/*/coppeliaSim.exe"):
            candidates.extend(Path(base).glob(pattern))
    candidates.append(Path("/Applications/coppeliaSim.app/Contents/MacOS/coppeliaSim"))
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate.resolve())
    raise LaunchError("CoppeliaSim was not found. Install it, start it manually, or use "
                      "--coppelia-path PATH (PowerShell: -CoppeliaPath PATH). "
                      "Use --backend headless for the local mode.")


def coppelia_python(output, no_install):
    interpreter = ROOT / ".venv-coppelia" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    check = [str(interpreter), "-c", "import importlib.metadata as m; "
             "assert m.version('coppeliasim-zmqremoteapi-client') == '2.0.4'"]
    if interpreter.is_file():
        result = run_step(check, ROOT, output / "client-check.txt", timeout=20)
        if result["exit"] == 0:
            return str(interpreter)
    if no_install:
        raise LaunchError("The project-local CoppeliaSim client is missing. Run once without --no-install "
                          "to create .venv-coppelia and install requirements-coppelia.txt.")
    print("Preparing the project-local Python environment for CoppeliaSim...", flush=True)
    if not interpreter.exists():
        result = run_step([sys.executable, "-m", "venv", str(ROOT / ".venv-coppelia")],
                          ROOT, output / "venv-setup.txt", timeout=120)
        if result["exit"] != 0:
            raise LaunchError("Could not create the local virtual environment; see venv-setup.txt")
    result = run_step([str(interpreter), "-m", "pip", "install", "--disable-pip-version-check",
                       "-r", str(ROOT / "requirements-coppelia.txt")],
                      ROOT, output / "client-install.txt", timeout=240)
    if result["exit"] != 0:
        raise LaunchError("CoppeliaSim client installation failed; see client-install.txt")
    return str(interpreter)


def start_coppelia(args, output):
    if port_open(args.host, args.port):
        return {"started_by_launcher": False, "host": args.host, "port": args.port}
    if args.host not in ("localhost", "127.0.0.1", "::1"):
        raise LaunchError("The remote CoppeliaSim endpoint is unavailable. Start it on the remote host.")
    exe = find_coppelia(args.coppelia_path)
    print("Starting CoppeliaSim and waiting for its API...", flush=True)
    # This is the requested interactive simulator, not a background helper.
    with (output / "coppelia-startup.txt").open("w", encoding="utf-8") as stream:
        child = subprocess.Popen([exe, f"-GzmqRemoteApi.rpcPort={args.port}"],
                                 cwd=str(Path(exe).parent), stdout=stream, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + args.startup_timeout
    while time.monotonic() < deadline:
        if child.poll() is not None:
            raise LaunchError("CoppeliaSim exited during startup; see coppelia-startup.txt")
        if port_open(args.host, args.port):
            return {"started_by_launcher": True, "pid": child.pid, "executable": exe,
                    "host": args.host, "port": args.port}
        time.sleep(0.25)
    raise LaunchError("CoppeliaSim did not expose its API before the startup timeout. "
                      "Check coppelia-startup.txt; the simulator has been left open.")


def report(output, summary):
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    esc = html.escape
    counts = summary.get("reference", {}).get("counts", {})
    labels = {"assigned": "Assigned tasks", "delivered": "Delivered", "sanctioned": "Sanctioned",
              "excused": "Excused", "regulationCandidates": "Regulation candidates",
              "trafficCandidates": "Traffic candidates", "bothCandidates": "Candidates in both classes"}
    count_rows = "".join(f"<tr><th>{esc(label)}</th><td>{counts.get(key, '—')}</td></tr>"
                         for key, label in labels.items())
    checks = "".join(f"<tr><th>{esc(name)}</th><td>{esc(value['status'])}</td>"
                     f"<td><a href='{esc(value['log'], quote=True)}'>Details</a></td></tr>"
                     for name, value in summary.get("pobserve", {}).items())
    error = f"<p class='error'>{esc(summary['error'])}</p>" if summary.get("error") else ""
    links = " · ".join(f'<a href="{name}">{label}</a>' for name, label in (
        ("events.jsonl", "Event log"), ("simulation.txt", "Simulation output"),
        ("python-observer.json", "Python reference output"), ("summary.json", "Machine-readable summary"),
        ("observer-build.txt", "Build output"), ("client-install.txt", "Client installation"),
        ("coppelia-startup.txt", "Simulator startup")) if (output / name).exists())
    rendered = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Warehouse run results</title><style>
:root{{color-scheme:light dark}}body{{font:16px/1.5 system-ui,sans-serif;max-width:850px;margin:32px auto;padding:0 20px}}
table{{border-collapse:collapse;width:100%;margin:20px 0}}th,td{{text-align:left;padding:8px;border-bottom:1px solid #8886}}
code{{overflow-wrap:anywhere}}a{{text-decoration:underline}}.error{{border-left:4px solid #c33;padding-left:12px}}
</style><h1>Warehouse run results</h1><p><strong>Status: {esc(summary['status'])}</strong></p>
<p>Backend: {esc(summary['backend'])} · Policy: {esc(summary['policy'])} · Run: <code>{esc(summary['run_id'])}</code></p>
{error}<h2>Task outcomes and candidate counts</h2><table>{count_rows}</table>
<p>Fairness counts identify candidates, not causal blame. The two candidate classes can overlap;
an excused task can subsequently be delivered.</p>
<h2>PObserve checks</h2><table><tr><th>Monitor group</th><th>Result</th><th>Output</th></tr>{checks}</table>
<p>{links}</p>
<p>Kinematic teaching simulation. Monitor verdicts cover the recorded events;
headless results do not validate simulator rendering or robot dynamics.</p>
</html>"""
    (output / "report.html").write_text(rendered, encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["headless", "coppelia"], default="headless")
    parser.add_argument("--policy", choices=["baseline", "suspend", "excuse"], default="baseline")
    parser.add_argument("--java", default="java", help="Java 17+ executable")
    parser.add_argument("--coppelia-path")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=23001, help="Dedicated prototype API port; use 23000 for a manually opened default instance")
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--human-at", type=float, default=6)
    parser.add_argument("--playback-speed", type=float, default=1)
    parser.add_argument("--intro-seconds", type=float, default=3)
    parser.add_argument("--startup-timeout", type=float, default=60)
    parser.add_argument("--simulation-timeout", type=float, default=300)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--no-install", action="store_true")
    parser.add_argument("--rebuild-observer", action="store_true")
    parser.add_argument("--unsafe-human", action="store_true")
    parser.add_argument("--open-report", action="store_true")
    args = parser.parse_args(argv)
    durations = (args.seconds, args.startup_timeout, args.simulation_timeout, args.human_at,
                 args.playback_speed, args.intro_seconds)
    if (not all(math.isfinite(value) for value in durations) or min(durations[:3]) <= 0
            or args.human_at < 0 or args.playback_speed <= 0 or args.intro_seconds < 0):
        parser.error("Durations/timeouts must be positive and human-at nonnegative")
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
    output_root = args.output_root.resolve() if args.output_root else ROOT / "artifacts/runs"
    output = output_root / run_id
    output.mkdir(parents=True, exist_ok=False)
    summary = dict(run_id=run_id, backend=args.backend, policy=args.policy,
                   status="starting", output=str(output), pobserve={})
    exit_code = 2
    print("Results directory:", output, flush=True)
    try:
        if sys.version_info < (3, 10):
            raise LaunchError("Python 3.10+ is required")
        java = executable(args.java)
        version = subprocess.run([java, "-version"], capture_output=True, text=True, timeout=15)
        text = version.stderr + version.stdout
        import re
        major = re.search(r'version\s+"(\d+)', text)
        if version.returncode != 0 or not major or int(major.group(1)) < 17:
            raise LaunchError("Java 17+ is required. Details: " + text.strip())
        summary["java"] = text.splitlines()[0]
        jar = ROOT / "dist/warehouse-observer-0.1.0.jar"
        if args.rebuild_observer or not jar.exists():
            print("Building the observer from source...", flush=True)
            built = run_step([sys.executable, str(ROOT / "tools/java_build.py")],
                             ROOT, output / "observer-build.txt", timeout=600)
            if built["exit"] != 0:
                raise LaunchError("Observer build failed. See observer-build.txt; rebuilding needs P 3.1.0 and a JDK.")
            jar = ROOT / "observer/target/warehouse-observer-0.1.0.jar"
        elif (ROOT / "release-manifest.json").exists():
            manifest = json.loads((ROOT / "release-manifest.json").read_text())
            expected = manifest.get("dist/" + jar.name)
            if expected and hashlib.sha256(jar.read_bytes()).hexdigest() != expected:
                raise LaunchError("The prebuilt observer differs from the release manifest. Rebuild it explicitly.")
        summary["observer_jar_sha256"] = hashlib.sha256(jar.read_bytes()).hexdigest()
        interpreter = sys.executable
        if args.backend == "coppelia":
            # Resolve the simulator before spending time installing a client.
            if not port_open(args.host, args.port) and args.host in ("localhost", "127.0.0.1", "::1"):
                find_coppelia(args.coppelia_path)
            interpreter = coppelia_python(output, args.no_install)
            summary["coppelia"] = start_coppelia(args, output)
        print("Running the simulation...", flush=True)
        demo = [interpreter, "-m", "warehouse_observer", "demo", "--backend", args.backend,
                "--policy", args.policy, "--log", str(output / "events.jsonl"), "--run-id", run_id,
                "--seconds", str(args.seconds), "--human-at", str(args.human_at),
                "--playback-speed", str(args.playback_speed), "--intro-seconds", str(args.intro_seconds),
                "--host", args.host, "--port", str(args.port)]
        if args.unsafe_human:
            demo.append("--unsafe-human")
        summary["simulation"] = run_step(demo, ROOT, output / "simulation.txt", timeout=args.simulation_timeout)
        if summary["simulation"]["exit"] not in (0, 1, 3):
            raise LaunchError("Simulation failed; see simulation.txt. A live simulator may need its Stop button after an interrupted connection.")
        reference = run_step([sys.executable, "-m", "warehouse_observer", "check", str(output / "events.jsonl")],
                             ROOT, output / "python-observer.json", timeout=30)
        if reference["exit"] not in (0, 1, 3):
            raise LaunchError("Reference observer rejected the log; see python-observer.json")
        summary["reference"] = json.loads((output / "python-observer.json").read_text())
        for spec in ("safety", "regulation", "traffic"):
            print("Running PObserve:", spec, flush=True)
            result = run_step([java, "-jar", str(jar), str(output / "events.jsonl"), spec],
                              ROOT, output / ("pobserve-" + spec + ".txt"), timeout=60)
            result["status"] = {0: "pass", 1: "violation" if spec == "safety" else "candidate found",
                                3: "inconclusive"}.get(result["exit"], "tool error")
            summary["pobserve"][spec] = result
        if any(r["status"] == "tool error" for r in summary["pobserve"].values()):
            raise LaunchError("A PObserve process failed; inspect its output file")
        if summary["reference"]["status"] == "violations" or summary["pobserve"]["safety"]["exit"] == 1:
            summary["status"], exit_code = "violations", 1
        elif reference["exit"] == 3 or any(r["exit"] == 3 for r in summary["pobserve"].values()):
            summary["status"], exit_code = "inconclusive", 3
        else:
            summary["status"], exit_code = "complete", 0
    except (LaunchError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        summary["status"], summary["error"] = "error", str(exc)
        print("ERROR:", exc, file=sys.stderr, flush=True)
    finally:
        summary["exit_code"] = exit_code
        report(output, summary)
        print("Status:", summary["status"], flush=True)
        print("Report:", output / "report.html", flush=True)
        if args.open_report:
            webbrowser.open((output / "report.html").as_uri())
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
