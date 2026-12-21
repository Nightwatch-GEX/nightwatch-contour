import json
import unittest
from datetime import date
from importlib.resources import files

from nightwatch_contour import StructuralScore, analyze_heatmap, assess_structure


def demo():
    return json.loads(files("nightwatch_contour").joinpath("demo.json").read_text("utf-8"))


def grid(values, expiry="2026-09-25"):
    return {
        "spot_usd": 100,
        "session_date_et": "2026-09-11",
        "cells": [
            {"strike_usd": k, "expiration": expiry, "net_dealer_gex_usd": v}
            for k, v in values.items()
        ],
    }


def contract(snapshot, direction="call", strike=105, expiry="2026-09-25"):
    return analyze_heatmap(snapshot, direction=direction, strike=strike, expiration=expiry)


class FormationTests(unittest.TestCase):
    def test_static_patterns_and_empty_band(self):
        cases = [
            ({95: 100, 102: 2}, "springboard", "below"),
            ({98: 1, 105: 100}, "cliff", "above"),
            ({98: 1, 99: 80, 100: 90, 101: 85}, "speed_bump", "contains_spot"),
            ({96: -100, 100: -1, 104: -90}, "range_bound", None),
            ({99: 50, 100: -40, 101: 45}, "unstructured", None),
            ({90: 50, 110: 50}, "out_of_band", None),
        ]
        for values, name, position in cases:
            with self.subTest(name=name):
                result = analyze_heatmap(grid(values))
                self.assertEqual((result.formation, result.formation_position), (name, position))
                self.assertIsNone(result.path)

    def test_normalization_uses_entire_profile_and_inclusive_band(self):
        self.assertEqual(analyze_heatmap(grid({95: 50, 110: 100})).formation, "springboard")
        self.assertEqual(analyze_heatmap(grid({95: 49, 110: 100})).formation, "unstructured")
        self.assertEqual(analyze_heatmap(grid({95: 25, 105: 100})).formation, "unstructured")

    def test_range_takes_precedence_over_anchor(self):
        result = analyze_heatmap(demo())
        self.assertEqual(result.formation, "range_bound")
        self.assertEqual(result.also_present, ("cliff",))

    def test_speed_bump_precedence_and_gaps(self):
        self.assertEqual(analyze_heatmap(grid({99: 100, 100: 80, 101: 25})).formation, "speed_bump")
        anchored = analyze_heatmap(grid({101: 100, 102: 60, 103: 25}))
        self.assertEqual(anchored.formation, "cliff")
        self.assertEqual(anchored.also_present, ("speed_bump",))
        one_side = analyze_heatmap(grid({99: 30, 101: 100, 102: 60, 103: 25}))
        self.assertEqual((one_side.formation, one_side.formation_position), ("speed_bump", "above"))
        split = analyze_heatmap(grid({95: 1, 96: 1, 97: 1, 101: 100, 102: 90, 104: 80}))
        self.assertNotIn("speed_bump", split.also_present)

    def test_signed_sums_and_same_day_exclusion(self):
        snap = grid({95: 500}, "2026-09-11")
        snap["cells"] += grid({95: -75, 103: 40})["cells"]
        snap["cells"] += grid({95: 20}, "2026-09-18")["cells"]
        result = analyze_heatmap(snap)
        self.assertEqual(result.formation, "springboard")
        wall = result.key_levels.dominant_wall
        self.assertEqual((wall.strike, wall.net_gex, wall.position), (95, -55, "below"))
        self.assertEqual(result.key_levels.peak_positive_gex.strike, 103)

    def test_no_positive_key_level(self):
        result = analyze_heatmap(grid({97: -2, 100: -5}))
        self.assertIsNone(result.key_levels.peak_positive_gex)
        self.assertEqual(result.key_levels.dominant_wall.position, "at_spot")

    def test_offsetting_expirations_leave_no_wall(self):
        snap = grid({95: 40})
        snap["cells"] += grid({95: -40}, "2026-09-18")["cells"]
        self.assertIsNone(analyze_heatmap(snap).key_levels.dominant_wall)


class PathTests(unittest.TestCase):
    def test_contracts_share_a_grid_but_have_distinct_paths(self):
        snap = demo()
        cases = [("CALL", 102, 10, 15, False), ("call", 105, 90, -85, True), ("put", 95, -90, 95, False)]
        for side, strike, path, mirror, thick in cases:
            with self.subTest(side=side, strike=strike):
                result = contract(snap, side, strike, date(2026, 9, 25))
                self.assertEqual(result.path.path_gex, path * 1_000_000)
                self.assertEqual(result.path.mirror_gex, mirror * 1_000_000)
                self.assertEqual(result.path.thick, thick)
                json.dumps(result.to_dict(), allow_nan=False)

    def test_path_dates_endpoints_and_tied_sums(self):
        snap = grid({95: 3, 100: 2, 105: 5}, "2026-09-18")
        snap["cells"] += grid({101: 99}, "2026-09-11")["cells"]
        snap["cells"] += grid({101: 99}, "2026-09-19")["cells"]
        path = contract(snap, expiry="2026-09-18").path
        self.assertEqual((path.path_gex, path.mirror_gex, path.strike_count), (5, 5, 1))
        self.assertFalse(path.thick)

    def test_no_path_without_cells_in_the_date_window(self):
        snap = grid({95: -60, 105: 80}, "2026-09-11")
        snap["cells"] += grid({95: -20, 105: 30})["cells"]
        for side, strike in (("call", 105), ("put", 95)):
            for expiry in ("2026-09-11", "2026-09-18"):
                with self.subTest(side=side, expiry=expiry):
                    self.assertIsNone(contract(snap, side, strike, expiry).path)


class ScoreTests(unittest.TestCase):
    def test_call_score(self):
        for values, same_day, expected in (
            ({95: 150, 98: 120, 103: 250}, {95: 2000}, 1),
            ({95: 150, 98: 120, 103: 250}, {}, 0),
            ({95: 300, 103: 250}, {95: 2000}, 0),
            ({95: 150, 103: 250}, {95: 2000}, 0),
            ({105: 100}, {}, -1),
            ({100: 150, 105: 100}, {}, 0),
            ({95: -100, 105: 80}, {}, -1),
            ({95: -100, 102: -120}, {}, 0),
        ):
            with self.subTest(values=values, same_day=same_day):
                snap = grid(values)
                snap["cells"] += grid(same_day, snap["session_date_et"])["cells"]
                self.assertEqual(assess_structure(contract(snap)).score, expected)

    def test_put_score_uses_the_grid_even_without_a_path(self):
        for values, expected in (
            ({95: -50, 105: 40}, 1), ({100: -50}, 1), ({100: 60}, 0), ({105: -60}, 0),
            ({105: 60}, -1), ({95: -100, 99: 80, 100: 75, 101: 60}, -1),
        ):
            for strike in (94, 98):
                with self.subTest(values=values, strike=strike):
                    result = contract(grid(values), "put", strike, "2026-09-11")
                    self.assertEqual(assess_structure(result).score, expected)

    def test_two_matches_still_deduct_one_point(self):
        call = contract(grid({100: -10, 105: 6}))
        put = contract(grid({99: 80, 100: 90, 101: 100}), "put", 95)
        self.assertEqual(assess_structure(call), StructuralScore(-1, (
            "thick_path", "cliff", "negative_wall_at_or_below_spot"
        )))
        self.assertEqual(assess_structure(put), StructuralScore(-1, ("speed_bump", "positive_wall_above_spot")))

    def test_missing_inputs_and_independent_evidence(self):
        self.assertIsNone(assess_structure(analyze_heatmap(demo())))
        self.assertIsNone(assess_structure(contract(grid({80: -40}), "put", 95)))
        self.assertIsNone(assess_structure(contract(grid({95: 0}), "put", 95)))
        self.assertIsNone(assess_structure(contract(demo(), strike=101)))
        self.assertIsNone(assess_structure(contract(demo(), expiry="2026-09-11")))
        outside = contract(grid({90: -100, 110: 60}), strike=110)
        self.assertEqual(outside.formation, "out_of_band")
        self.assertEqual(assess_structure(outside).score, -1)
        same_day = grid({99: 80, 100: 90, 101: 100}, "2026-09-11")
        self.assertEqual(assess_structure(contract(same_day, "put", 95)).score, -1)


class InputTests(unittest.TestCase):
    def test_invalid_snapshot(self):
        for value in (None, {}, {"data": None}, grid({}), grid({100: "nan"})):
            with self.assertRaises(ValueError):
                analyze_heatmap(value)
        for spot in (0, True, "nan", float("inf")):
            with self.assertRaises(ValueError):
                analyze_heatmap(dict(grid({100: 1}), spot_usd=spot))

    def test_skipped_cells_and_duplicate_keys(self):
        snap = grid({105: 10})
        snap["cells"] += [None, {}, *grid({105: "inf", 106: False})["cells"]]
        snap["cells"] += grid({105: "40.5"})["cells"]
        result = analyze_heatmap(snap)
        self.assertEqual(result.skipped_cells, 4)
        self.assertEqual(result.key_levels.dominant_wall.net_gex, 40.5)

    def test_invalid_or_incomplete_contract(self):
        for side, strike, expiry in [
            ("bad", 105, "2026-09-25"),
            ("call", -1, "2026-09-25"),
            ("put", 95, None),
            ("put", 95, "2026-09-10"),
            (None, 100, None),
        ]:
            with self.assertRaises(ValueError):
                contract(demo(), side, strike, expiry)

    def test_metadata_and_time_zone(self):
        snap = demo()
        snap["data"]["generated_at"] = "2000-09-11T10:30:00-04:00"
        self.assertEqual(analyze_heatmap(snap).freshness, "stale")
        snap["data"]["generated_at"] = "2000-09-11T10:30:00"
        self.assertEqual(analyze_heatmap(snap).freshness, "unknown")
        for seconds, expected in [(900, "fresh"), (901, "stale"), (-1, "unknown")]:
            snap["_meta"] = {"data_freshness_seconds": seconds}
            self.assertEqual(analyze_heatmap(snap).freshness, expected)
