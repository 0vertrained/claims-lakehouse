#!/usr/bin/env python3
"""Make the claim files: one a month, with the faults that real files have.

    python3 tools/make_claims.py

Every person, claim and amount is made up. The same seed always makes the same files, so
anyone can repeat a run and get the same numbers.

A row is one answer from a payer to one claim: PAID or DENIED. Each month's file holds

  10,000  first answers to that month's claims: 1,200 are denials, and 100 name no payer
     480  second answers to claims denied the month before: 288 now paid, 192 denied again
          (not in the first file)
      50  rows that are in the file a second time, 6 of them denials
      30  rows whose amount says n/a, 10 of them denials
      20  rows without a claim id, 5 of them denials

The last file also holds 10 old answers that arrive late: denials of claims that have been
paid since.

The last month goes to data/later and the others to data/landing, so that a new file can
arrive after the first load. Each file has a control total beside it, as a sender would give
one: how many rows, and how much money. data/answer_key.json holds what a correct pipeline
should find, worked out here in plain Python.
"""

from __future__ import annotations

import csv
import json
import random
from calendar import monthrange
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

SEED = 2026
MONTHS = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
LATER = MONTHS[-1]

COLUMNS = [
    "claim_id",
    "member_id",
    "payer_code",
    "service_date",
    "billed_amount",
    "status",
    "denial_code",
    "answered_at",
]
PAYERS = {"MCR": "Medicare", "MCD": "Medicaid", "COM": "Commercial", "EMP": "Employer plan"}
# The numbers are the industry's own codes. The words are mine.
DENIAL_CODES = {
    "16": "Information missing or wrong",
    "18": "Same claim sent before",
    "29": "Filed too late",
    "50": "Not medically necessary",
    "197": "No prior authorization",
}

Row = dict  # one line of a file, every value as text


def dollars(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def cents(amount: str) -> int:
    whole, part = amount.split(".")
    return int(whole) * 100 + int(part)


class Maker:
    def __init__(self, seed: int = SEED) -> None:
        self.random = random.Random(seed)
        self.claims = 0

    def pick(self, weights: dict[str, int]) -> str:
        return self.random.choices(list(weights), list(weights.values()))[0]

    def denial_code(self) -> str:
        return self.pick({"16": 30, "18": 15, "29": 10, "50": 20, "197": 25})

    def first_answer(self, month: str, denied: bool, payer: bool = True) -> Row:
        """A claim from this month and the payer's first answer, 3 to 20 days later."""
        self.claims += 1
        year, number = map(int, month.split("-"))
        day = 1 + int(self.random.random() * monthrange(year, number)[1])
        served = datetime(year, number, day)
        seconds = int(self.random.random() * 86_400)
        answered = served + timedelta(days=3 + int(self.random.random() * 17), seconds=seconds)
        size = self.random.random()  # cubed below, so most claims are small and a few large
        return {
            "claim_id": f"C{self.claims:06d}",
            "member_id": f"M{1 + int(self.random.random() * 8_000):05d}",
            "payer_code": self.pick({"MCR": 35, "MCD": 25, "COM": 28, "EMP": 12}) if payer else "",
            "service_date": served.date().isoformat(),
            "billed_amount": dollars(4_000 + int(200_000 * size * size * size)),
            "status": "DENIED" if denied else "PAID",
            "denial_code": self.denial_code() if denied else "",
            "answered_at": answered.isoformat(),
        }

    def second_answer(self, first: Row, paid: bool) -> Row:
        """The payer's next answer to a claim it denied, 14 to 29 days after the first."""
        wait = timedelta(days=14 + int(self.random.random() * 15), hours=1)
        answered = datetime.fromisoformat(first["answered_at"]) + wait
        return {
            **first,
            "status": "PAID" if paid else "DENIED",
            "denial_code": "" if paid else self.denial_code(),
            "answered_at": answered.isoformat(),
        }

    def files(self) -> dict[str, list[Row]]:
        """Every month's rows, by month."""
        made: dict[str, list[Row]] = {}
        denied_before: list[Row] = []  # last month's denials, which may get a second answer
        paid_since: dict[str, list[Row]] = {}  # month: denials paid in the file after it
        for month in MONTHS:
            denied = [self.first_answer(month, denied=True) for _ in range(1_188)]
            paid = [self.first_answer(month, denied=False) for _ in range(8_712)]
            no_payer = [self.first_answer(month, n < 12, payer=False) for n in range(100)]
            rows = denied + paid + no_payer

            again = self.random.sample(denied_before, 480) if denied_before else []
            rows += [self.second_answer(first, paid=n < 288) for n, first in enumerate(again)]
            paid_since[month] = again[:288]

            rows += self.random.sample(denied, 6) + self.random.sample(paid, 44)

            no_amount = [self.first_answer(month, denied=n < 10) for n in range(30)]
            rows += [{**row, "billed_amount": "n/a"} for row in no_amount]
            no_id = [self.first_answer(month, denied=n < 5) for n in range(20)]
            rows += [{**row, "claim_id": ""} for row in no_id]

            if month == LATER:
                rows += self.random.sample(paid_since[MONTHS[-2]], 10)

            self.random.shuffle(rows)
            made[month] = rows
            denied_before = denied
        return made


def answer_key(rows: list[Row]) -> dict:
    """What a correct pipeline finds in these rows."""
    usable = [r for r in rows if r["claim_id"] and r["billed_amount"] != "n/a"]
    answers = {(r["claim_id"], r["answered_at"]): r for r in usable}
    newest: dict[str, Row] = {}
    for key in sorted(answers):  # by claim, then by time, so the newest answer stays
        newest[key[0]] = answers[key]
    denied = [r for r in newest.values() if r["status"] == "DENIED"]
    return {
        "rows": len(rows),
        "claims": len(newest),
        "older_answers": len(answers) - len(newest),
        "repeats": len(usable) - len(answers),
        "set_aside": len(rows) - len(usable),
        "denied_claims": len(denied),
        "denied_amount": dollars(sum(cents(r["billed_amount"]) for r in denied)),
        "report": report(denied),
    }


def report(denied: list[Row]) -> list[list]:
    """The new report, as it should come out: month, payer, code, claims, dollars."""
    groups: dict[tuple, list[int]] = defaultdict(list)
    for r in denied:
        payer = PAYERS.get(r["payer_code"], "Unknown")
        groups[r["service_date"][:7], payer, r["denial_code"]].append(cents(r["billed_amount"]))
    return [[*key, len(found), dollars(sum(found))] for key, found in sorted(groups.items())]


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def make(data: Path) -> dict:
    """Write every file under data, and return the answer key."""
    files = Maker().files()
    for month, rows in files.items():
        folder = data / ("later" if month == LATER else "landing")
        name = f"claims_{month}.csv"
        write_csv(folder / "claims" / name, COLUMNS, [[r[c] for c in COLUMNS] for r in rows])
        money = sum(cents(r["billed_amount"]) for r in rows if r["billed_amount"] != "n/a")
        write_csv(
            folder / "control" / name,
            ["file", "rows", "billed_total"],
            [[name, len(rows), dollars(money)]],
        )
    reference = data / "landing" / "reference"
    write_csv(reference / "payers.csv", ["payer_code", "payer"], list(PAYERS.items()))
    write_csv(reference / "denial_codes.csv", ["code", "reason"], list(DENIAL_CODES.items()))

    first = [row for month in MONTHS[:-1] for row in files[month]]
    key = {"first_load": answer_key(first), "after_the_late_file": answer_key(first + files[LATER])}
    (data / "answer_key.json").write_text(json.dumps(key, indent=1) + "\n")
    return key


if __name__ == "__main__":
    for when, found in make(Path(__file__).resolve().parents[1] / "data").items():
        counts = ", ".join(f"{k} {v:,}" for k, v in found.items() if isinstance(v, int))
        print(f"{when}: {counts}, denied_amount ${found['denied_amount']}")
