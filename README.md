# Claims lakehouse

Insurance claims go through bronze, silver and gold tables on Databricks and replace an old
denial report. The old report and the new one run side by side on the same files, and every
difference between them gets a cause.

This is a project for learning. All the data is made up: there is no real person, claim or
payer in it.

## Status

- [x] The claim files, with known faults in them
- [x] The old report
- [x] The rules for when the two reports agree, written before the first comparison
- [x] Bronze: each file loaded once
- [x] Silver: one row for each claim, checked
- [ ] Gold: the new report
- [ ] Who may read what, in Unity Catalog
- [ ] One job that runs it all, defined in this repository
- [ ] The old and the new report compared

Bronze and silver have run on Databricks, on the free edition. Six files gave 63,000 rows in
bronze and 60,000 claims in silver, and a second run of each changed nothing. The checks and the
new report have been tried in test catalogs, deleted since. The report matched the answer key in
every cell, and in a catalog broken on purpose each check caught its fault.

## The files

There is one CSV file a month, from May to November 2026. A row is one answer from a payer to
one claim, so a claim that was denied and paid later has two rows:

```
claim_id,member_id,payer_code,service_date,billed_amount,status,denial_code,answered_at
C001040,M01279,EMP,2026-05-21,42.03,DENIED,29,2026-05-31T07:22:54
```

Real files have faults, so these do too. Their numbers are known, which shows whether the
pipeline finds them all:

| In each file | Rows | What should happen to them |
|---|---|---|
| First answers to new claims, 1,200 of them denials | 10,000 | One row each in silver |
| of those, claims that name no payer | 100 | Kept, under Unknown |
| Second answers to claims denied the month before (not in May) | 480 | The newest answer counts |
| Rows that are in the file twice | 50 | Count once |
| Rows with an amount of `n/a` | 30 | Set aside, with the reason |
| Rows without a claim id | 20 | Set aside, with the reason |

May to October are loaded first: 63,000 rows. November arrives later. It also brings 10 old
denials of claims that have been paid since, and they must not undo the payment.

Beside each file is a control total, as a sender would give it: the number of rows and the
money in them. `data/answer_key.json` holds what a correct pipeline should find, worked out in
plain Python.

The denial codes are the numbers the industry uses. The words for them are my own.

## The old report

`old_report/denial_report.sql` counts denied claims by month, payer and reason. It stands in
for a report that ran for years in SSRS or Excel, and it has the faults such reports often
have:

- It counts answers, not claims. A claim that was denied twice counts twice, and a claim that
  was paid later still counts as denied.
- It leaves out claims that name no payer, because the join to the list of payers drops them.
- It counts rows nobody can use. An amount of `n/a` becomes 0 dollars.

## When do the two reports agree?

These rules were written before the first comparison, so that no gap could bend them.

1. Both reports read the same files.
2. Counts have to match exactly, and money to the cent, for each month, payer and reason. A
   grand total proves little, because two mistakes can cancel out in it.
3. The new report counts a claim once, as long as its newest answer is a denial.
4. Where the two differ, every row behind the difference needs one of these causes:

   | Cause | Old report | New report |
   |---|---|---|
   | Paid later | counts it | leaves it out |
   | Denied again | counts every denial | counts the claim once |
   | In the file twice | counts both rows | counts the claim once |
   | Not usable | counts it | sets it aside, with the reason |
   | No payer | leaves it out | counts it under Unknown |

5. A difference without a cause stops the job.
6. In a real move, the owner of the report decides which number is right and when it changes.

## Run it

The files, the old report and the tests need Python 3.9 or newer and nothing else:

```bash
python3 tools/make_claims.py
python3 old_report/run.py 2026-10
python3 -m unittest
```

The rest runs on Databricks. The free edition is enough. Install the
[Databricks command line tool](https://docs.databricks.com/aws/en/dev-tools/cli/install), sign
in, and upload the notebooks:

```bash
databricks auth login
databricks bundle deploy
```

Then, in the workspace, open `claims-lakehouse/files/notebooks`:

1. Run `0_setup`. It makes the catalog `claims_dev` with its schemas and volumes.
2. Upload the first six files:

   ```bash
   databricks fs cp -r data/landing dbfs:/Volumes/claims_dev/landing/files
   ```

3. Run `1_bronze`, `2_silver`, `3_checks` and `4_gold`, in this order.
