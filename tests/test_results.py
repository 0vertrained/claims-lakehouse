"""The report that came out of Databricks is the one the answer key asks for."""

import csv
import unittest
from pathlib import Path

from tools.make_claims import Maker, answer_key

SAVED = Path(__file__).parents[1] / "docs" / "results" / "2026-12-24" / "denials_by_month.csv"


class SavedReport(unittest.TestCase):
    def test_every_line_matches_the_answer_key(self):
        with SAVED.open(newline="") as file:
            saved = [
                [r["month"], r["payer"], r["denial_code"], int(r["denied_claims"]), r["denied_amount"]]
                for r in csv.DictReader(file)
            ]
        rows = [row for month in Maker().files().values() for row in month]
        self.assertEqual(sorted(saved), answer_key(rows)["report"])
        self.assertEqual(len(saved), 169)


if __name__ == "__main__":
    unittest.main()
