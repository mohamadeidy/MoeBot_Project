import json
from pathlib import Path
import sys
import tempfile
import unittest
from itertools import permutations
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
import group9_all_paths as p
import group9_sequence as s


class Paths(unittest.TestCase):
    def test_ties_repartition_independent(self):
        for r in permutations([(1, 12), (1, 20), (7, 10)]):
            self.assertEqual(p.resolve(5, [r, [(10, None)]]), (10, 20))

    def test_root_tie_and_expired_alternative(self):
        roles = [[(1, 4), (4, 10), (6, None)], [(10, None)]]
        self.assertEqual(p.resolve(5, roles, 10), (None, 10))
        self.assertEqual(p.resolve(5, roles), (10, None))
        self.assertEqual(p.resolve(5, [[(1, 10)], [(10, None)]]), (None, None))

    def test_gap_and_replacement(self):
        self.assertEqual(p.resolve(1, [[(1, 8), (9, None)], [(3, None)]]), (3, 8))
        self.assertEqual(p.resolve(1, [[(1, 8), (8, None)], [(3, None)]]), (3, None))
        self.assertEqual(p.resolve(1, [[(1, 2), (9, None)], [(3, None)]]), (9, None))
        self.assertEqual(p.resolve(1, [[], [(3, None)]]), (None, None))


class Sequence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.notify = Mock()
        self.launch = Mock(side_effect=AssertionError("unauthorized launch"))

    def run_queue(self):
        s.sequence(self.root, self.root / "work", "preview", self.launch, self.notify)

    def put(self, g, name, obj, field=None):
        folder = self.root / f"Group_{g}"
        folder.mkdir(exist_ok=True)
        if field:
            obj[field] = s.digest(obj)
        (folder / (name + ".json")).write_text(json.dumps(obj))
        return obj

    def close(self, g, parent, edge=False):
        u = self.put(g, "union", dict(group=g, status="PASS", expected_shards=1, observed_manifests=1))
        r = self.put(g, "release", dict(group=g, status="PASS", predecessor_closure_hash=parent), "release_hash")
        h = self.put(g, "handoff", dict(source_group=g, target_group=g+1, status="PASS",
                     union_report_hash=s.digest(u), release_hash=s.digest(r)), "manifest_hash")
        return self.put(g, "closure", dict(group=g, status="OFFICIALLY_CLOSED", officially_closed=True,
                         predecessor_closure_hash=parent, handoff_hash=h["manifest_hash"],
                         release_hash=r["release_hash"], robustness_edge_pass=edge), "closure_hash")["closure_hash"]

    def test_pending_stops_before_next(self):
        self.put(10, "preflight", dict(status="PASS"))
        self.run_queue()
        self.assertEqual(self.notify.call_args.kwargs["group"], 9)
        self.launch.assert_not_called()

    def test_shards_complete_not_closure(self):
        pf = self.put(9, "preflight", dict(status="PASS"), "report_hash")
        def done(folder, g, parent, work):
            self.assertEqual(g, 9)
            work.mkdir(parents=True)
            return pf["report_hash"]
        self.launch.side_effect = done
        self.run_queue()
        self.run_queue()
        self.assertEqual(self.launch.call_count, 1)
        self.assertEqual(self.notify.call_args.kwargs["group"], 9)

    def test_false_or_wrong_parent(self):
        self.put(9, "closure", dict(group=9, status="PASS", officially_closed=False), "closure_hash")
        with self.assertRaises(ValueError):
            self.run_queue()
        self.close(9, "other")
        with self.assertRaises(ValueError):
            self.run_queue()

    def test_changed_union(self):
        self.close(9, s.CP8)
        self.put(9, "union", dict(group=9, status="PASS", expected_shards=2, observed_manifests=2))
        with self.assertRaises(ValueError):
            self.run_queue()

    def test_serial_until_review(self):
        parent = s.CP8
        for g in range(9, 14):
            parent = self.close(g, parent)
            self.run_queue()
            self.assertEqual(self.notify.call_args.kwargs["group"], g+1)
        self.close(14, parent)
        with self.assertRaises(ValueError):
            self.run_queue()
        self.close(14, parent, True)
        self.run_queue()
        self.assertEqual(self.notify.call_args.kwargs["group"], 15)
        self.assertFalse(self.notify.call_args.kwargs["broker_enabled"])
        self.launch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
