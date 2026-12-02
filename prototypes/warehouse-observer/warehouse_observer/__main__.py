import argparse
import json
import sys
from .events import EventLog
from .backends import HeadlessBackend, CoppeliaBackend
from .controller import Simulation
from .observe import check_log


def main():
    parser = argparse.ArgumentParser(description="Warehouse simulation and observation prototype")
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo")
    demo.add_argument("--backend", choices=["headless", "coppelia"], default="headless")
    demo.add_argument("--policy", choices=["baseline", "suspend", "excuse"], default="baseline")
    demo.add_argument("--log", default="artifacts/demo.jsonl")
    demo.add_argument("--run-id", default="demo", help="Use a unique identifier when collecting multiple runs")
    demo.add_argument("--seconds", type=float, default=60)
    demo.add_argument("--human-at", type=float, default=6)
    demo.add_argument("--human-stay", type=float, default=4)
    demo.add_argument("--deadline1", type=int, default=13)
    demo.add_argument("--deadline2", type=int, default=25)
    demo.add_argument("--speed", type=float, default=1)
    demo.add_argument("--host", default="localhost")
    demo.add_argument("--port", type=int, default=23000)
    demo.add_argument("--playback-speed", type=float, default=1, help="CoppeliaSim display speed; logical movement and deadlines are unchanged")
    demo.add_argument("--intro-seconds", type=float, default=3, help="Show the prepared CoppeliaSim scene before movement")
    demo.add_argument("--unsafe-human", action="store_true", help="Intentional protocol fault for negative testing")
    check = sub.add_parser("check")
    check.add_argument("log")
    args = parser.parse_args()
    try:
        if args.command == "demo":
            if min(args.seconds, args.speed, args.deadline1, args.deadline2, args.playback_speed) <= 0 or min(args.human_at, args.human_stay, args.intro_seconds) < 0:
                parser.error("Use positive durations/speed/deadlines and nonnegative human times")
            backend = HeadlessBackend() if args.backend == "headless" else CoppeliaBackend(
                args.host, args.port, args.playback_speed, args.intro_seconds)
            log = EventLog(args.log, run_id=args.run_id)
            Simulation(backend, log, args.policy, args.human_at, args.human_stay,
                       (args.deadline1, args.deadline2), args.speed, args.unsafe_human).run(args.seconds)
            result = check_log(args.log)
        else:
            result = check_log(args.log)
        print(json.dumps(result, indent=2))
        return {"complete": 0, "violations": 1, "inconclusive": 3}[result["status"]]
    except (ValueError, OSError, ImportError, RuntimeError) as exc:
        print(json.dumps({"status": "input-or-tool-error", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
