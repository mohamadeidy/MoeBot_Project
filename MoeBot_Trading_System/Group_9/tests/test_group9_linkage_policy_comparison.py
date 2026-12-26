"""Small synthetic cases only. No server, vault or market access."""
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
import group9_linkage_policy_comparison as g


def fixture(pair=20, linked=24, raw=30, continuation=20):
    components = [[10, "ctx", "h", g.PROTECTED, "EXACT_IDENTITY", linked,
                   "event" if linked is not None else None],
                  [pair, "confirm", "h2", "pa_continuation_after_pullback",
                   "EXACT_IDENTITY", None, None]]
    z = dict(root_key="a", root_hash="hash", family=g.ST, year=2023, root_av=10,
             root_invalidator_av=raw, selected_path_later_invalidator_av=g.first(raw, linked))
    for prefix in ("exact", "derived"):
        z[prefix + "_pair_av"] = pair
        z[prefix + "_pair_json"] = json.dumps(components) if pair is not None else None
    terminal = ("completed_descriptive_candidate" if continuation is not None
                and (raw is None or continuation < raw) else
                "invalidated_candidate" if raw is not None else "no_terminal_candidate")
    life = dict(root_key="a", root_hash="hash", year=2023, opposite_av=raw,
                continuation_av=continuation, candidate_terminal=terminal,
                candidate_terminal_av=g.first(raw, continuation))
    return z, life


def classify(z, life, event):
    links = Mock()
    links.since_origin.return_value = event
    return g.classify(z, life, links)


class PolicyTests(unittest.TestCase):
    def test_alternative_tie_is_not_selected_tie(self):
        tags = classify(*fixture(), 20)
        self.assertTrue({"selected_AFTER_PAIR", "any_AT_PAIR", "tie_at_pair",
                         "linked_during_formation", "policy_changes_outcome"} <= set(tags))

    def test_selected_tie_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "INACTIVE_SELECTION"):
            classify(*fixture(linked=20), 20)
        with self.assertRaisesRegex(ValueError, "INACTIVE_ROOT"):
            classify(*fixture(raw=20), 20)

    def test_root_completed_descriptively(self):
        tags = classify(*fixture(linked=None), 31)
        self.assertTrue({"opposite_after_descriptive_completion",
                         "root_terminal_changes_selected_followup",
                         "selected_NO_OBSERVED_EVENT", "other_link_first_after_pair"} <= set(tags))
        tags = classify(*fixture(continuation=30), 24)
        self.assertNotIn("opposite_after_descriptive_completion", tags)

    def test_later_alternative_changes_time_only(self):
        tags = classify(*fixture(), 21)
        self.assertIn("policy_changes_time_or_outcome", tags)
        self.assertNotIn("policy_changes_outcome", tags)
        self.assertIn("other_link_first_after_pair", tags)
        self.assertNotIn("policy_changes_time_or_outcome", classify(*fixture(), 24))

    def test_no_pair_no_censor_inference(self):
        self.assertEqual(classify(*fixture(pair=None, raw=None, continuation=None), None),
                         ["no_pair", "no_pair_unresolved"])
        self.assertEqual(classify(*fixture(pair=None, continuation=None), None),
                         ["no_pair", "no_pair_root_event"])

    def test_only_mtf(self):
        z, _ = fixture(linked=None, raw=None)
        z.update(family=g.ICT, exact_pair_av=None, exact_pair_json=None)
        z["derived_pair_json"] = json.dumps([
            [12, "s", "h", "ict_mss_fvg_delivery", "DERIVED_MTF_NOT_RELEASED", None, None],
            [20, "p", "i", "ict_return_to_imbalance", "DERIVED_MTF_NOT_RELEASED", None, None]])
        tags = classify(z, None, None)
        self.assertIn("mtf_required", tags)
        self.assertIn("no_link_event_since_origin", tags)

    def test_earlier_expiry_then_formation(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE opposite_event(year,subject_id,availability,definition_id);
        INSERT INTO opposite_event VALUES(2023,'early',8,'dow_protected_pullback'),
                                          (2023,'later',10,'dow_protected_pullback');
        CREATE TABLE evidence_link(root_key,role,definition_id,support_id);
        INSERT INTO evidence_link VALUES('a','structure_context','dow_protected_pullback','early');
        CREATE TABLE structural_interval(year,symbol,support_tf,support_direction,
                                          first_ordinal,last_ordinal,root_key,role);
        INSERT INTO structural_interval VALUES(2023,'X','H1','bullish',0,1,'a','structure_context');
        CREATE TABLE support_axis(ordinal,subject_id,definition_id,year,role,symbol,tf,direction);
        INSERT INTO support_axis VALUES(0,'other','dow_advancing_structure',2023,
                                       'structure_context','X','H1','bullish'),
                                       (1,'later','dow_protected_pullback',2023,
                                       'structure_context','X','H1','bullish');
        """)
        links = g.Recheck(dict.fromkeys(("integ", "life", "st"), db))
        z, life = fixture()
        z["earliest_linked_invalidator_av"] = 8
        self.assertEqual(links.since_origin(z), 10)
        self.assertIn("before_pair", g.classify(z, life, links))
        z["earliest_linked_invalidator_av"] = 7
        with self.assertRaisesRegex(ValueError, "EARLIEST_LINK"):
            links.since_origin(z)


if __name__ == "__main__":
    unittest.main()
