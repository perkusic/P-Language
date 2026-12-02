import copy
import json
from pathlib import Path
import tempfile
import unittest
from warehouse_observer.p_trace import convert, coordinates, read_trace

ROOT = Path(__file__).resolve().parents[1]


class TraceTests(unittest.TestCase):
    def example(self, name):
        folder = ROOT / "p_trace/examples" / name
        data = json.loads((folder / "timeline.json").read_text())
        return folder, data

    def test_normal_model_finishes_at_both_destinations(self):
        _, data = self.example("normal")
        state = data["frames"][-1]["state"]
        self.assertEqual("outside", state["human"])
        self.assertEqual([0, 0, 0], state["zoneVersions"])
        for r in state["robots"].values():
            self.assertEqual("delivery confirmed", r["status"])
            self.assertEqual(r["destination"], r["place"])
        self.assertIsNone(state["assertion"])

    def test_normal_trace_never_shares_zone_one_with_human(self):
        for case in ("normal", "normal-seed2", "normal-seed3"):
            with self.subTest(case=case):
                _, data = self.example(case)
                inside = [f["state"] for f in data["frames"] if f["state"]["human"] == "inside"]
                self.assertTrue(inside)
                for state in inside:
                    self.assertFalse(any(r["location"] == "zone" and r["place"] == 1 for r in state["robots"].values()))

    def test_unsafe_counterexample_is_not_corrected_by_renderer(self):
        _, data = self.example("unsafe")
        state = data["frames"][-1]["state"]
        self.assertEqual("inside", state["human"])
        self.assertTrue(any(r["location"] == "zone" and r["place"] == 1 for r in state["robots"].values()))
        self.assertIn("N6 violated", state["assertion"])

    def test_interrupted_send_observation_is_preserved(self):
        _, data = self.example("fairness")
        observed = [f for f in data["frames"] if f["monitorOnly"]]
        self.assertEqual(1, len(observed))
        self.assertEqual("eSanction", observed[0]["event"])
        self.assertIn("regulation-caused", data["frames"][-1]["state"]["assertion"])

    def test_sending_norm_change_does_not_install_it(self):
        _, data = self.example("normal")
        frames = data["frames"]
        found = False
        for before, after in zip(frames, frames[1:]):
            if after["event"] == "eNormChange" and after["recordType"] == "SendEvent":
                self.assertEqual(before["state"]["zoneVersions"], after["state"]["zoneVersions"])
                found = True
        self.assertTrue(found)

    def test_every_frame_points_to_exact_original_record(self):
        for case in ("normal", "unsafe", "fairness"):
            folder, data = self.example(case)
            raw = read_trace(folder / "raw.trace.json")
            indices = [f["sourceIndex"] for f in data["frames"]]
            self.assertEqual(sorted(set(indices)), indices)
            for frame in data["frames"]:
                source = raw[frame["sourceIndex"] - 1]
                self.assertEqual(source["type"], frame["recordType"])
                self.assertEqual(source["details"].get("payload"), frame["payload"])

    def test_converter_reproduces_all_exported_snapshots(self):
        for case in ("normal", "unsafe", "fairness"):
            folder, data = self.example(case)
            self.assertEqual(data, convert(folder / "raw.trace.json", data["metadata"]))

    def test_leave_does_not_invent_a_next_location(self):
        _, data = self.example("normal")
        frame = next(f for f in data["frames"] if f["event"] == "eZoneLeft")
        robot = frame["state"]["robots"][str(frame["payload"]["robotId"])]
        self.assertEqual("unlocated", robot["location"])
        self.assertEqual((123, 456), coordinates(robot, (123, 456)))

    def test_multiple_schedules_and_invalid_spatial_ids_are_rejected(self):
        folder, data = self.example("unsafe")
        raw = read_trace(folder / "raw.trace.json")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "raw.json"
            path.write_text(json.dumps([raw, raw]))
            with self.assertRaises(ValueError): read_trace(path)
            changed = copy.deepcopy(raw)
            event = next(r for r in changed if r["type"] == "Announce" and r["details"].get("event") == "eZoneEntered")
            event["details"]["payload"]["zone"] = 99
            path.write_text(json.dumps(changed))
            with self.assertRaises(ValueError): convert(path, data["metadata"])


if __name__ == "__main__":
    unittest.main()
