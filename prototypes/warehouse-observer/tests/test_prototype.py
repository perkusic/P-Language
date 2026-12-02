import copy
import json
from pathlib import Path
import tempfile
import unittest

from warehouse_observer.backends import HeadlessBackend
from warehouse_observer.controller import Simulation
from warehouse_observer.events import EventLog, write_fixture
from warehouse_observer.geometry import zones_at
from warehouse_observer.observe import check_log, check_rows, read_log


class PrototypeTests(unittest.TestCase):
    def simulate(self, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.jsonl"
            log = EventLog(path)
            Simulation(HeadlessBackend(), log, **kwargs).run()
            return read_log(path), check_log(path)

    def fixture(self, events):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.jsonl"
            write_fixture(path, [{"event": "CONFIG"}, *events])
            return read_log(path)

    def test_body_still_intersects_after_centre_crossed(self):
        self.assertIn(0, zones_at((1.1, 0)))
        self.assertNotIn(0, zones_at((1.21, 0)))

    def test_normal_run_completes_and_exposes_candidates(self):
        rows, result = self.simulate()
        self.assertEqual("complete", result["status"])
        self.assertEqual(2, result["counts"]["assigned"])
        self.assertEqual(1, result["counts"]["bothCandidates"])
        self.assertEqual(1, result["counts"]["sanctioned"])
        # No release is logged while this robot's physical zone is occupied.
        occupied = set()
        for row in rows:
            key = row.get("robotId"), row.get("zone")
            if row["event"] == "ZONE_ENTERED": occupied.add(key)
            elif row["event"] == "ZONE_LEFT": occupied.remove(key)
            elif row["event"] == "RELEASE": self.assertNotIn(key, occupied)

    def test_suspension_in_same_scenario_changes_outcomes(self):
        _, result = self.simulate(policy="suspend")
        self.assertEqual("complete", result["status"])
        self.assertEqual(2, result["counts"]["delivered"])
        self.assertEqual(0, result["counts"]["sanctioned"])

    def test_excused_delivery_can_finish_without_a_sanction(self):
        _, result = self.simulate(policy="excuse", human_at=3, deadlines=(6, 25))
        self.assertEqual("complete", result["status"])
        self.assertEqual(1, result["counts"]["excused"])
        self.assertEqual(2, result["counts"]["delivered"])
        self.assertEqual(0, result["counts"]["sanctioned"])

    def test_no_safety_regression_across_human_arrival_times(self):
        for policy in ("baseline", "suspend", "excuse"):
            for arrival in (0, 3, 6, 10):
                with self.subTest(policy=policy, arrival=arrival):
                    _, result = self.simulate(policy=policy, human_at=arrival)
                    self.assertEqual([], result["violations"])

    def test_unsafe_authorization_is_detected(self):
        _, result = self.simulate(unsafe_human=True, human_at=4)
        self.assertIn("LockoutBeforeEntry", {v["property"] for v in result["violations"]})

    def test_late_arrival_does_not_skip_cooldown(self):
        rows, result = self.simulate(deadlines=(13, 9))
        self.assertEqual("complete", result["status"])
        sanctions = {r["robotId"]: r for r in rows if r["event"] == "SANCTION"}
        self.assertIn(2, sanctions)
        for row in rows:
            if row["event"] == "RETURNED":
                s = sanctions[row["robotId"]]
                self.assertGreaterEqual(row["simTime"] + 1e-8, s["simTime"] + s["cooldown"])

    def test_sanction_without_expiry(self):
        rows = self.fixture([{"event": "TASK_CREATED", "taskId": 1, "robotId": 1, "dueTick": 3},
                             {"event": "SANCTION", "taskId": 1}])
        self.assertIn("SanctionOnlyAfterExpiry", {v["property"] for v in check_rows(rows)["violations"]})

    def test_wrong_abort_does_not_hide_pending_adaptation(self):
        rows = self.fixture([{"event": "ADAPT_START", "adaptationId": 1, "tick": 0},
                             {"event": "ADAPT_ABORT", "adaptationId": 2},
                             {"event": "TICK", "tick": 11}])
        props = {v["property"] for v in check_rows(rows)["violations"]}
        self.assertIn("AdaptationCorrelation", props)
        self.assertIn("AdaptationBoundedTime", props)

    def test_correct_abort_ends_measurement(self):
        rows = self.fixture([{"event": "ADAPT_START", "adaptationId": 1, "tick": 0},
                             {"event": "ADAPT_ABORT", "adaptationId": 1},
                             {"event": "TICK", "tick": 11}])
        self.assertEqual([], check_rows(rows)["violations"])

    def test_post_expiry_delay_not_charged_to_task(self):
        rows = self.fixture([{"event": "TASK_CREATED", "taskId": 1, "robotId": 1, "dueTick": 3},
                             {"event": "EXPIRED", "taskId": 1},
                             {"event": "DELAY", "taskId": 1, "cause": "CLOSED"},
                             {"event": "SANCTION", "taskId": 1}])
        self.assertEqual(0, check_rows(rows)["counts"]["regulationCandidates"])

    def test_abandon_sanction_order_does_not_change_count(self):
        prefix = [{"event": "TASK_CREATED", "taskId": 1, "robotId": 1, "dueTick": 3},
                  {"event": "DELAY", "taskId": 1, "cause": "CLOSED"},
                  {"event": "EXPIRED", "taskId": 1}]
        for tail in (["ABANDON", "SANCTION"], ["SANCTION", "ABANDON"]):
            rows = self.fixture(prefix + [{"event": e, "taskId": 1} for e in tail])
            self.assertEqual(1, check_rows(rows)["counts"]["regulationCandidates"])

    def test_short_log_is_inconclusive(self):
        rows = self.fixture([{"event": "TASK_CREATED", "taskId": 1, "robotId": 1, "dueTick": 30}])
        self.assertEqual("inconclusive", check_rows(rows)["status"])

    def test_suppressed_sanction_is_detected_when_ticks_continue(self):
        rows = self.fixture([{"event": "TASK_CREATED", "taskId": 1, "robotId": 1, "dueTick": 3},
                             {"event": "EXPIRED", "taskId": 1}, {"event": "TICK", "tick": 5}])
        self.assertIn("TaskBoundedResponse", {v["property"] for v in check_rows(rows)["violations"]})

    def test_complete_claim_cannot_hide_pending_task(self):
        rows = self.fixture([{"event": "TASK_CREATED", "taskId": 1, "robotId": 1, "dueTick": 30},
                             {"event": "RUN_END", "complete": True}])
        self.assertIn("ClosedRun", {v["property"] for v in check_rows(rows)["violations"]})

    def test_missing_line_is_detected_before_monitoring(self):
        rows, _ = self.simulate()
        rows.pop(next(i for i, r in enumerate(rows) if r["event"] == "ZONE_LEFT"))
        with self.assertRaisesRegex(ValueError, "sequence"):
            check_rows(rows)

    def test_unknown_event_is_rejected(self):
        rows = self.fixture([])
        rows[0]["event"] = "UNSUPPORTED"
        with self.assertRaises(ValueError): check_rows(rows)

    def test_mixed_sessions_are_rejected(self):
        rows, _ = self.simulate()
        rows[-1]["run"] = "another-session"
        with self.assertRaisesRegex(ValueError, "session"):
            check_rows(rows)

    def test_log_output_uses_portable_lf(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.jsonl"
            write_fixture(path, [{"event": "CONFIG"}])
            self.assertNotIn(b"\r\n", path.read_bytes())


if __name__ == "__main__":
    unittest.main()
