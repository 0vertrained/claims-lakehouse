"""The old report's faults, one at a time, on a handful of rows."""

import tempfile
import unittest
from pathlib import Path

from old_report.run import run
from tools.make_claims import COLUMNS, write_csv

PAID, DENIED = "PAID", "DENIED"


def answer(claim, status, day, payer="MCR", amount="100.00"):
    code = "50" if status == DENIED else ""
    return [claim, "M1", payer, "2026-05-02", amount, status, code, f"2026-05-{day:02d}T08:00:00"]


class OldReport(unittest.TestCase):
    def report(self, *rows):
        with tempfile.TemporaryDirectory() as folder:
            claims, payers = Path(folder) / "claims.csv", Path(folder) / "payers.csv"
            write_csv(claims, COLUMNS, list(rows))
            write_csv(payers, ["payer_code", "payer"], [["MCR", "Medicare"]])
            return run([claims], payers)

    def test_a_denied_claim_counts_once(self):
        rows = self.report(answer("C1", DENIED, 10), answer("C2", PAID, 10))
        self.assertEqual(rows, [("2026-05", "Medicare", "50", 1, 100.0)])

    def test_a_claim_denied_twice_counts_twice(self):
        rows = self.report(answer("C1", DENIED, 10), answer("C1", DENIED, 20))
        self.assertEqual(rows[0][3:], (2, 200.0))

    def test_a_claim_paid_later_still_counts(self):
        rows = self.report(answer("C1", DENIED, 10), answer("C1", PAID, 20))
        self.assertEqual(rows[0][3:], (1, 100.0))

    def test_a_claim_without_a_payer_is_missing(self):
        self.assertEqual(self.report(answer("C1", DENIED, 10, payer="")), [])

    def test_an_amount_it_cannot_read_counts_as_zero_dollars(self):
        rows = self.report(answer("C1", DENIED, 10, amount="n/a"))
        self.assertEqual(rows[0][3:], (1, 0.0))


if __name__ == "__main__":
    unittest.main()
