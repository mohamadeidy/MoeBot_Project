"""No vault or broker access. Failure, resume, order and rule boundaries."""
import os
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
import group9_master_v5 as m
import group9_v5_admission as w


class ContinuationTests(unittest.TestCase):
    def test_resume_and_advance(self):
        seen = []
        def run(name, args):
            seen.append((name, args))
            return dict(counts={"n": 1}, digest=m.hashed([name, args]), seconds=1)
        stages = {"one": (None, {"n": 2}), "two": (None, {"n": 2})}
        mod = SimpleNamespace(plan=lambda *_: {"a": 1, "b": 2}, run_unit=run, STAGES=stages)
        with tempfile.TemporaryDirectory() as tmp, patch.object(m, "OUTPUT", Path(tmp)), \
                patch.object(m, "capacity", lambda: 1), ThreadPoolExecutor(max_workers=1) as pool:
            p = Path(tmp) / "progress.sqlite"
            with closing(m.open_book(p, "pin")) as c:
                m.save(c, "pin", "one", "a", run("one", 1))
            for _ in range(2):
                with closing(m.open_book(p, "pin")) as c:
                    parents = {}
                    for stage in stages:
                        parents[stage] = m.run_stage(c, mod, "pin", stage, {}, 1, pool, parents)
            self.assertEqual(seen, [("one", 1), ("one", 2), ("two", 1), ("two", 2)])
            self.assertEqual(m.read_checked(Path(tmp) / "two.json")["parents"]["one"], parents["one"])
            with closing(m.open_book(p, "pin")) as c:
                c.execute("UPDATE unit SET result='{}' WHERE name='a'")
                with self.assertRaisesRegex(RuntimeError, "CHECKPOINT_DRIFT"):
                    m.resume(c, "pin", "one", {"a", "b"})

    def test_lock_and_atomic_receipt(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(m, "OUTPUT", Path(tmp)):
            p = Path(tmp) / "receipt.json"
            m.write_checked(p, {"proof": 1})
            with self.assertRaisesRegex(RuntimeError, "EXISTING_ARTIFACT"):
                m.write_checked(p, {"proof": 2})
            self.assertEqual(m.read_checked(p)["proof"], 1)
            with closing(sqlite3.connect(Path(tmp) / "owner.sqlite")) as lock, patch.object(m, "execute") as run:
                lock.execute("BEGIN EXCLUSIVE")
                self.assertEqual(m.dispatch("fake"), 0)
                run.assert_not_called()

    def test_partitions(self):
        for stage in ("admission", "linkage", "chains", "locations"):
            groups = {}
            for lo, hi in w.plan(stage, {}).values():
                prefix = lo.split("_")[-1]
                groups.setdefault(lo[:-len(prefix)], []).append((lo, hi))
            for base, spans in groups.items():
                self.assertTrue(spans[0][0].startswith(base+"00"))
                self.assertEqual(spans[-1][1], base + "g")
                self.assertTrue(all(left[1] == right[0] for left, right in zip(spans, spans[1:])))

    def test_temporal_edges(self):
        self.assertEqual(w.conflicts(10, 14, 8, 15), "expired_before_root_only")
        self.assertEqual(w.conflicts(10, 14, 8, 14), "linked_during_formation")
        self.assertEqual(w.conflicts(10, 14, 10, 10), "linked_during_formation")
        self.assertEqual(w.conflicts(10, None, 8, 14), "no_pair")
        self.assertEqual(w.conflicts(10, 14, 16, 16), "no_early_linked_conflict")
        with self.assertRaisesRegex(RuntimeError, "UNION"):
            m.check_totals({"roots": 7}, {"roots": 8})

    def test_integrity_vs_temporary_failure(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(m, "OUTPUT", Path(tmp)):
            with patch.object(m, "execute", side_effect=OSError("busy")):
                self.assertEqual(m.dispatch("fake"), 0)
            with patch.object(m, "execute", side_effect=RuntimeError("drift")) as run:
                self.assertEqual(m.dispatch("fake"), 0)
                run.assert_not_called()
                with patch.object(m.time, "time", return_value=9999999999):
                    self.assertEqual(m.dispatch("fake"), 2)
                    self.assertEqual(m.dispatch("fake"), 2)
                self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
