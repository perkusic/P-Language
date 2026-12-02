"""Generate real headless-run samples plus clearly labelled negative fixtures."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from warehouse_observer.backends import HeadlessBackend
from warehouse_observer.controller import Simulation
from warehouse_observer.events import EventLog, write_fixture

root = Path(__file__).resolve().parents[1]
samples = root / "observer/src/test/resources/samples"
samples.mkdir(parents=True, exist_ok=True)
for policy in ("baseline", "suspend", "excuse"):
    Simulation(HeadlessBackend(), EventLog(samples / (policy + ".jsonl"), run_id=policy), policy=policy).run()
Simulation(HeadlessBackend(), EventLog(samples / "unsafe.jsonl", run_id="unsafe"),
           unsafe_human=True, human_at=4).run()
Simulation(HeadlessBackend(), EventLog(samples / "excuse-short.jsonl", run_id="excuse-short"),
           policy="excuse", human_at=3, deadlines=(6, 25)).run()
write_fixture(samples / "wrong-abort.jsonl", [
    {"event": "CONFIG"}, {"event": "ADAPT_START", "adaptationId": 1, "tick": 0},
    {"event": "ADAPT_ABORT", "adaptationId": 2}, {"event": "TICK", "tick": 11}])
write_fixture(samples / "no-expiry.jsonl", [
    {"event": "CONFIG"}, {"event": "TASK_CREATED", "taskId": 1, "robotId": 1, "dueTick": 3},
    {"event": "SANCTION", "taskId": 1}])
write_fixture(samples / "pending.jsonl", [
    {"event": "CONFIG"}, {"event": "TASK_CREATED", "taskId": 1, "robotId": 1, "dueTick": 30}])
write_fixture(samples / "missing-sanction.jsonl", [
    {"event": "CONFIG"}, {"event": "TASK_CREATED", "taskId": 1, "robotId": 1, "dueTick": 3},
    {"event": "EXPIRED", "taskId": 1}, {"event": "TICK", "tick": 5}])
print("Wrote headless execution samples and negative fixtures to", samples)
