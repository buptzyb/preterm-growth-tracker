import unittest

import growth_report as report


class FeedingSummaryTest(unittest.TestCase):
    def setUp(self):
        self.cfg = report.feeding_settings({
            "feeding_config": {
                "feed_order": [
                    "hour",
                    "breast_milk_ml",
                    "early_formula_water_ml",
                    "term_formula_water_ml",
                ],
                "breast_milk_kcal_per_ml": 0.67,
                "formulas": {
                    "early_formula_water_ml": {
                        "name": "早产儿配方",
                        "kcal_per_ml_water": 0.813,
                        "water_to_solution_ratio": 10 / 9,
                    },
                    "term_formula_water_ml": {
                        "name": "足月儿配方",
                        "kcal_per_ml_water": 0.67 * 10 / 9,
                        "water_to_solution_ratio": 10 / 9,
                    },
                },
            }
        })

    def test_legacy_three_column_feed_treats_new_formula_as_zero(self):
        summary = report.summarize_feeds([[0, 10, 20]], self.cfg)
        self.assertEqual(summary["breast_ml"], 10)
        self.assertEqual(summary["formulas"]["early_formula_water_ml"]["water_ml"], 20)
        self.assertEqual(summary["formulas"]["term_formula_water_ml"]["water_ml"], 0)

    def test_dual_formula_fallback_totals(self):
        feeds = [
            [0, 0, 60, 30], [3, 0, 60, 30],
            [6, 100, 0, 0], [9, 100, 0, 0], [12, 100, 0, 0],
            [15, 100, 0, 0], [18, 100, 0, 0],
            [21, 0, 60, 30],
        ]
        summary = report.summarize_feeds(feeds, self.cfg)
        self.assertEqual(summary["breast_ml"], 500)
        self.assertEqual(summary["formula_water_ml"], 270)
        self.assertAlmostEqual(summary["formula_solution_ml"], 300)
        self.assertAlmostEqual(summary["actual_ml"], 800)
        self.assertAlmostEqual(summary["kcal"], 548.34, places=2)


if __name__ == "__main__":
    unittest.main()
