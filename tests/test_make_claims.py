"""The claim files hold what tools/make_claims.py says they hold."""

import csv
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from tools.make_claims import LATER, MONTHS, Maker, answer_key, make


class ClaimFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = Maker().files()

    def test_the_same_seed_makes_the_same_rows(self):
        self.assertEqual(self.files, Maker().files())
        self.assertNotEqual(self.files, Maker(seed=1).files())

    def test_each_file_has_the_faults_it_should(self):
        for month, rows in self.files.items():
            with self.subTest(month):
                answers = 10_000 + (0 if month == MONTHS[0] else 480)
                late = 10 if month == LATER else 0
                self.assertEqual(len(rows), answers + 50 + 30 + 20 + late)
                self.assertEqual(sum(r["billed_amount"] == "n/a" for r in rows), 30)
                self.assertEqual(sum(r["claim_id"] == "" for r in rows), 20)
                self.assertEqual(sum(r["payer_code"] == "" for r in rows), 100)
                self.assertEqual(len(rows) - len({tuple(r.values()) for r in rows}), 50)

    def test_every_row_can_be_accounted_for(self):
        first = [row for month in MONTHS[:-1] for row in self.files[month]]
        key = answer_key(first)
        self.assertEqual(key["rows"], 63_000)
        self.assertEqual(key["claims"], 60_000)
        self.assertEqual(key["older_answers"], 2_400)
        self.assertEqual(key["repeats"], 300)
        self.assertEqual(key["set_aside"], 300)
        self.assertEqual(60_000 + 2_400 + 300 + 300, 63_000)
        # 1,200 a month, less the 288 that were paid later, for all but the last month.
        self.assertEqual(key["denied_claims"], 5 * (1_200 - 288) + 1_200)
        self.assertEqual(sum(line[3] for line in key["report"]), key["denied_claims"])

    def test_the_late_old_answers_are_denials_of_claims_paid_since(self):
        before = [row for month in MONTHS[:-1] for row in self.files[month]]
        seen = {(r["claim_id"], r["answered_at"]) for r in before if r["claim_id"]}
        late = [r for r in self.files[LATER] if (r["claim_id"], r["answered_at"]) in seen]
        self.assertEqual(len(late), 10)
        paid = {r["claim_id"] for r in before if r["status"] == "PAID"}
        for row in late:
            self.assertEqual(row["status"], "DENIED")
            self.assertIn(row["claim_id"], paid)

    def test_control_totals_match_the_files(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            make(data)
            controls = sorted(data.glob("*/control/*.csv"))
            self.assertEqual(len(controls), len(MONTHS))
            for control in controls:
                with control.open(newline="") as file:
                    (total,) = csv.DictReader(file)
                with (control.parents[1] / "claims" / control.name).open(newline="") as file:
                    rows = list(csv.DictReader(file))
                money = sum(Decimal(r["billed_amount"]) for r in rows if r["billed_amount"] != "n/a")
                self.assertEqual(total["file"], control.name)
                self.assertEqual(int(total["rows"]), len(rows))
                self.assertEqual(Decimal(total["billed_total"]), money)


if __name__ == "__main__":
    unittest.main()
