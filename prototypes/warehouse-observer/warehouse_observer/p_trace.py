"""Read PChecker JSON directly. Never call the Python demo controller.

P moves between discrete locations. Coordinates and display duration are
illustrative; they are neither physical measurements nor model time.
"""
import copy
import hashlib
import json
from pathlib import Path


def read_trace(path):
    rows = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if rows and isinstance(rows[0], list):
        if len(rows) != 1:
            raise ValueError("Choose one schedule; concatenated schedules are not a single execution")
        rows = rows[0]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty PChecker JSON trace")
    for row in rows:
        if not isinstance(row, dict) or "type" not in row or not isinstance(row.get("details"), dict):
            raise ValueError("Malformed PChecker record")
    return rows


def convert(path, metadata):
    rows = read_trace(path)
    robots, controllers = {}, {}
    initial = {}

    def bind(mapping, key, value):
        if key in mapping and mapping[key] != value:
            raise ValueError("Conflicting machine identity: " + key)
        mapping[key] = value

    for row in rows:
        d = row["details"]
        event, p = d.get("event"), d.get("payload")
        if row["type"] == "SendEvent" and event == "eTaskAssigned":
            task = p["task"]
            rid = task["robotId"]
            if rid not in (1, 2) or task["origin"] not in (0, 1) or task["dest"] not in (0, 1):
                raise ValueError("This renderer supports two robots and stations A/B")
            bind(robots, d["target"], rid)
            if str(rid) in initial:
                raise ValueError("Repeated assignments need a separate renderer extension")
            initial[str(rid)] = {"location": "station", "place": task["origin"],
                                 "origin": task["origin"], "destination": task["dest"],
                                 "task": task["taskId"], "status": "not yet assigned"}
        if row["type"] == "SendEvent" and event == "eRequestZone":
            bind(controllers, d["target"], p["zone"])
            bind(robots, d["sender"], p["robotId"])
        if row["type"] == "SendEvent" and event == "eNormChangeAck":
            bind(controllers, d["sender"], p["zone"])
    if set(initial) != {"1", "2"}:
        raise ValueError("Both original task assignments must be present")
    state = {"robots": initial, "human": "outside", "zoneVersions": [0, 0, 0],
             "tick": 0, "assertion": None}
    frames = []

    def add(index, row, fallback=False):
        frames.append({"sourceIndex": index + 1, "recordType": row["type"],
                       "event": row["details"].get("event", row["type"]),
                       "payload": row["details"].get("payload"),
                       "log": row["details"].get("log", ""), "monitorOnly": fallback,
                       "state": copy.deepcopy(state)})

    for index, row in enumerate(rows):
        typ, d = row["type"], row["details"]
        event, p = d.get("event"), d.get("payload")
        selected, fallback = False, False
        if typ == "Announce":
            selected = True
            if event in ("eZoneEntered", "eZoneLeft", "eBayEntered", "eBayLeft"):
                rid, zone = p["robotId"], p["zone"]
                if str(rid) not in initial or zone not in (0, 1, 2):
                    raise ValueError("Unexpected spatial event")
                r = state["robots"][str(rid)]
                r["location"] = ("zone" if event == "eZoneEntered" else "bay" if event == "eBayEntered" else "unlocated")
                r["place"] = zone
            elif event == "eHumanEnter":
                state["human"] = "inside"
            elif event == "eTaskAbandoned":
                state["robots"][str(p["robotId"])]["status"] = "abandoned"
        elif typ == "SendEvent":
            selected = event in {"eTaskAssigned", "eHumanRequest", "eHumanAccessGranted", "eHumanAccessRefused",
                                 "eHumanExit", "eArrived", "eReturned", "eSanction", "eDeliveryConfirmed",
                                 "eNormChange", "eNormChangeAck", "eNormCommit", "ePreempt", "eGrant", "eDeny"}
            if event == "eTaskAssigned":
                state["robots"][str(p["task"]["robotId"])]["status"] = "assigned"
            elif event == "eHumanRequest":
                state["human"] = "waiting"
            elif event == "eHumanExit":
                state["human"] = "outside"
            elif event == "eArrived":
                r = state["robots"][str(p["robotId"])]
                r["location"], r["place"] = "station", r["destination"]
            elif event in ("eSanction", "eDeliveryConfirmed"):
                state["robots"][str(p["robotId"])]["status"] = "sanctioned" if event == "eSanction" else "delivery confirmed"
            elif event == "eReturned":
                # No station is encoded in this event: do not invent a move.
                state["robots"][str(p)]["status"] = "return reported"
        elif typ == "DequeueEvent":
            if event == "eTick" and d.get("id", "").startswith("ObligationManager("):
                if not isinstance(p, int):
                    raise ValueError("Invalid logical tick")
                state["tick"], selected = p, True
            elif event == "eNormChange" and d.get("id") in controllers:
                zone, version = controllers[d["id"]], p["version"]
                if zone not in (0, 1, 2) or version not in (0, 1):
                    raise ValueError("Invalid local norm installation")
                state["zoneVersions"][zone], selected = version, True
        elif typ == "MonitorProcessEvent":
            # An assertion can interrupt send before SendEvent is recorded.
            # Preserve that observation explicitly, without duplicating an
            # Announce already recorded before its synchronous monitors ran.
            next_action = next((r for r in rows[index + 1:] if not r["type"].startswith("Monitor")), None)
            previous = next((r for r in reversed(rows[:index]) if not r["type"].startswith("Monitor")), None)
            produced = previous and previous["type"] == "Announce" and previous["details"].get("event") == event
            if next_action and next_action["type"] == "AssertionFailure" and not produced:
                selected, fallback = True, True
                if event == "eSanction":
                    state["robots"][str(p["robotId"])]["status"] = "sanction observed by monitor"
        elif typ == "AssertionFailure":
            state["assertion"], selected = d.get("error", d.get("log")), True
        if selected:
            add(index, row, fallback)
    if not frames:
        raise ValueError("No supported domain events")
    return {"schema": 1, "metadata": {**metadata, "rawTraceSha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
            "rawRecords": len(rows), "initialPositions": "Derived from task origin fields in this trace",
            "semantics": "Discrete P locations; animation duration and connecting paths are illustrative. No Python demo controller is executed.",
            "unlocated": "After a leave event, the next location is unknown until another spatial event; the drawing retains its previous position with a question mark.",
            "bayCapacity": "Not constrained by this renderer; shared bays remain shared in the trace."}, "frames": frames}


def coordinates(robot, previous=None):
    kind, place = robot["location"], robot["place"]
    if kind == "station":
        return (-2.2 if place == 0 else 6.2, 0)
    if kind in ("zone", "bay"):
        return (place * 2, -1.3 if kind == "bay" else 0)
    return previous


def write_html(data, path):
    template = (Path(__file__).with_name("p_trace_viewer.html")).read_text(encoding="utf-8")
    encoded = json.dumps(data).replace("<", "\\u003c").replace("&", "\\u0026")
    Path(path).write_text(template.replace("__TRACE_DATA__", encoded), encoding="utf-8")
