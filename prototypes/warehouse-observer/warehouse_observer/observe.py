"""Strict JSONL validation, reference invariants and whole-log task counts.

The Python observer is a reference implementation, not a PObserve execution.
Fairness candidates are counted separately from safety/progress violations.
"""
import json
import math
from collections import Counter
from pathlib import Path

REGULATION = {"CLOSED", "EVACUATED", "DIRECTION"}
TRAFFIC = {"OCCUPIED", "OUTRANKED"}
REQUIRED = {
    "CONFIG": {}, "TASK_CREATED": {"taskId": int, "robotId": int, "dueTick": int},
    "TICK": {"tick": int}, "DUE_UPDATED": {"taskId": int, "dueTick": int},
    "ZONE_ENTERED": {"robotId": int, "zone": int}, "ZONE_LEFT": {"robotId": int, "zone": int},
    "BAY_ENTERED": {"robotId": int, "zone": int}, "BAY_LEFT": {"robotId": int, "zone": int},
    "HUMAN_ENTERED": {"zone": int}, "HUMAN_LEFT": {"zone": int},
    "NORM_COMMITTED": {"closed": bool, "adaptationId": int},
    "ADAPT_START": {"adaptationId": int, "tick": int},
    "ADAPT_END": {"adaptationId": int}, "ADAPT_ABORT": {"adaptationId": int},
    "EXPIRED": {"taskId": int}, "SANCTION": {"taskId": int},
    "DELIVERED": {"taskId": int}, "EXCUSED": {"taskId": int},
    "ABANDON": {"taskId": int}, "RETURNED": {"robotId": int},
    "DELAY": {"taskId": int, "cause": str}, "REQUEST": {"robotId": int, "zone": int},
    "GRANT": {"robotId": int, "zone": int}, "RELEASE": {"robotId": int, "zone": int},
    "PREEMPT": {"robotId": int, "zone": int}, "PREPARE": {"adaptationId": int, "zone": int},
    "ACK": {"adaptationId": int, "zone": int}, "HUMAN_AUTHORIZED": {},
    "RUN_END": {"complete": bool},
}


def read_log(path):
    rows = []
    for n, text in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not text.strip():
            continue
        try:
            row = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Line {n}: invalid JSON: {exc.msg}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"Line {n}: expected an object")
        rows.append(row)
    validate(rows)
    return rows


def validate(rows):
    if not rows or rows[0].get("event") != "CONFIG":
        raise ValueError("The first event must be CONFIG")
    key = rows[0].get("warehouse"), rows[0].get("run")
    if not all(isinstance(k, str) and k for k in key):
        raise ValueError("Nonempty warehouse and run identifiers are required")
    previous_time = -1.0
    for i, row in enumerate(rows, 1):
        if row.get("schema") != 1 or (row.get("warehouse"), row.get("run")) != key:
            raise ValueError(f"Event {i}: one schema and one session are required per file")
        if type(row.get("seq")) is not int or row["seq"] != i:
            raise ValueError(f"Event {i}: missing, duplicate or out-of-order sequence number")
        t = row.get("simTime")
        if type(t) not in (int, float) or not math.isfinite(t) or t < 0 or t < previous_time:
            raise ValueError(f"Event {i}: invalid or decreasing simulation time")
        previous_time = t
        event = row.get("event")
        if event not in REQUIRED:
            raise ValueError(f"Event {i}: unsupported event {event!r}")
        for field, kind in REQUIRED[event].items():
            if type(row.get(field)) is not kind:
                raise ValueError(f"Event {i}: {field} must be {kind.__name__}")
        if "zone" in row and (type(row["zone"]) is not int or row["zone"] not in range(3)):
            raise ValueError(f"Event {i}: zone outside 0..2")
        for field in ("taskId", "robotId", "adaptationId"):
            if field in row and (type(row[field]) is not int or row[field] <= 0):
                raise ValueError(f"Event {i}: invalid {field}")
        if event == "DELAY" and row["cause"] not in REGULATION | TRAFFIC:
            raise ValueError(f"Event {i}: unknown delay cause")
        if event == "CONFIG" and i != 1:
            raise ValueError("Split restarts into separate session files")
        if event == "RUN_END" and i != len(rows):
            raise ValueError("Events after RUN_END are not allowed")


def check_rows(rows):
    validate(rows)
    occupancy, bays, tasks, pending = {}, {}, {}, {}
    human, closed = False, False
    violations = []
    tick = 0

    def fail(prop, row, message):
        violations.append(dict(property=prop, seq=row["seq"], message=message))

    for row in rows:
        event = row["event"]
        rid, zone, tid = row.get("robotId"), row.get("zone"), row.get("taskId")
        if event in ("ZONE_ENTERED", "BAY_ENTERED"):
            state = occupancy if event == "ZONE_ENTERED" else bays
            if zone in state:
                fail("ZoneMutualExclusion" if state is occupancy else "BayCapacityOne", row,
                     f"zone/bay {zone} already occupied by robot {state[zone]}")
            state[zone] = rid
            if event == "ZONE_ENTERED" and zone == 1:
                if human:
                    fail("NoRobotWithHuman", row, "Robot entered with human inside")
                if closed:
                    fail("NoStaleAdmission", row, "Robot entered after committed closure")
        elif event in ("ZONE_LEFT", "BAY_LEFT"):
            state = occupancy if event == "ZONE_LEFT" else bays
            if state.get(zone) != rid:
                fail("TraceConsistency", row, "Exit without matching entry")
            else:
                state.pop(zone)
        elif event == "HUMAN_ENTERED":
            if zone != 1 or human:
                fail("TraceConsistency", row, "Expected one human in zone 1")
            human = True
            if 1 in occupancy:
                fail("NoRobotWithHuman", row, "Human entered an occupied zone")
            if not closed:
                fail("LockoutBeforeEntry", row, "Human entered before committed closure")
        elif event == "HUMAN_LEFT":
            if not human:
                fail("TraceConsistency", row, "Human exit without entry")
            human = False
        elif event == "NORM_COMMITTED":
            closed = row["closed"]
            if not closed and human:
                fail("NoReopenWithHuman", row, "Reopened while human was still inside")
        elif event == "TASK_CREATED":
            if tid in tasks:
                fail("TaskIntegrity", row, "Task identifier reused")
            tasks[tid] = dict(due=row["dueTick"], expired=False, sanctioned=False,
                              delivered=False, excused=False, causes=set(), open=True)
        elif event in ("DUE_UPDATED", "DELAY", "EXPIRED", "SANCTION", "DELIVERED", "EXCUSED", "ABANDON"):
            if tid not in tasks:
                fail("TaskIntegrity", row, "Event for unknown task")
                continue
            task = tasks[tid]
            if event == "DUE_UPDATED":
                task["due"] = row["dueTick"]
            elif event == "DELAY" and task["open"]:
                task["causes"].add(row["cause"])
            elif event == "EXPIRED":
                if task["expired"]:
                    fail("TaskIntegrity", row, "Duplicate expiry")
                task["expired"], task["open"] = True, False
            elif event == "SANCTION":
                if not task["expired"]:
                    fail("SanctionOnlyAfterExpiry", row, "Sanction without prior expiry")
                if task["delivered"] or task["sanctioned"] or task["excused"]:
                    fail("NoDoubleOutcome", row, "Conflicting or duplicate sanction")
                task["sanctioned"], task["open"] = True, False
            elif event == "DELIVERED":
                if task["sanctioned"] or task["delivered"]:
                    fail("NoDoubleOutcome", row, "Conflicting or duplicate delivery")
                task["delivered"], task["open"] = True, False
            elif event == "EXCUSED":
                if task["sanctioned"] or task["delivered"] or task["excused"]:
                    fail("TaskIntegrity", row, "Conflicting or duplicate excusal")
                task["excused"], task["open"] = True, False
            elif event == "ABANDON":
                task["open"] = False
        elif event == "ADAPT_START":
            aid = row["adaptationId"]
            if pending or aid in pending:
                fail("AdaptationCorrelation", row, "Overlapping adaptation")
            pending[aid] = row["tick"]
        elif event in ("ADAPT_END", "ADAPT_ABORT"):
            aid = row["adaptationId"]
            if aid not in pending:
                fail("AdaptationCorrelation", row, "Outcome for a different adaptation")
            else:
                pending.pop(aid)
        elif event == "TICK":
            if row["tick"] <= tick:
                fail("TraceConsistency", row, "Non-increasing tick")
            tick = row["tick"]
            for task_id, task in tasks.items():
                if not any(task[x] for x in ("sanctioned", "delivered", "excused")) and tick > task["due"] + 1:
                    fail("TaskBoundedResponse", row, f"Task {task_id} unresolved past due+1")
            for aid, started in pending.items():
                if tick - started > 10:
                    fail("AdaptationBoundedTime", row, f"Adaptation {aid} unresolved past 10 ticks")
    counts = Counter(assigned=len(tasks))
    for task in tasks.values():
        for flag in ("delivered", "sanctioned", "excused"):
            counts[flag] += int(task[flag])
        reg, traffic = bool(task["causes"] & REGULATION), bool(task["causes"] & TRAFFIC)
        if task["sanctioned"]:
            counts["regulationCandidates"] += int(reg)
            counts["trafficCandidates"] += int(traffic)
            counts["bothCandidates"] += int(reg and traffic)
            counts["unclassifiedSanctions"] += int(not reg and not traffic)
    for key in ("assigned", "delivered", "sanctioned", "excused", "regulationCandidates",
                "trafficCandidates", "bothCandidates", "unclassifiedSanctions"):
        counts[key] += 0
    complete = rows[-1]["event"] == "RUN_END" and rows[-1]["complete"]
    if complete and (human or occupancy or bays or pending or any(
            not any(task[x] for x in ("sanctioned", "delivered", "excused")) for task in tasks.values())):
        fail("ClosedRun", rows[-1], "Pending resources/obligations at a declared complete end")
    return dict(status="violations" if violations else "complete" if complete else "inconclusive",
                events=len(rows), counts=dict(counts), violations=violations,
                interpretation="Fairness counts are candidates, not proof of causal blame.")


def check_log(path):
    return check_rows(read_log(path))
