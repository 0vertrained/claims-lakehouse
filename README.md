# Claims lakehouse

Insurance claims go through bronze, silver and gold tables on Databricks and replace an old
denial report. The old report and the new one run side by side on the same files, and every
difference between them gets a cause.

This is a project for learning. All the data is made up: there is no real person, claim or
payer in it.

It has run on Databricks' free edition. Through November 2026 the old report says 9,625 denied
claims and the new one 6,672, and each claim in between has a cause.
[docs/results.md](docs/results.md) has the runs, the numbers and what they don't show.

## How it works

One job runs five notebooks in a row. Each waits for the one before it, and if one fails, those
after it don't start.

| Step | What it does |
|---|---|
| `1_bronze` | Loads each new file once, as it came, with Auto Loader |
| `2_silver` | Keeps one checked row for each claim, with its newest answer |
| `3_checks` | Stops the run if the numbers don't add up |
| `4_gold` | Builds the new report |
| `5_compare` | Explains every difference to the old report, or stops |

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

## Who may read what

`notebooks/access.sql` sets this in Unity Catalog. Access goes to groups, never to one person.

| | landing and bronze | silver | gold |
|---|---|---|---|
| `claims_analysts` read the report | no | no | yes |
| `claims_denial_team` follow up on single denials | no | yes, with member ids | yes |
| everyone else | no | no | no |

A member id stands for a person, so in silver a mask shows it to the denial team only. Everyone
else sees `***`, even the owner of the table. The report has no member ids at all.

As the owner I can also open the files and bronze, where the member ids are not masked. In
production the owner would be the job, and not a person.

A mask changes what a query gets, without an error. The job runs as someone who isn't on the
denial team, so it sees `***` too. That's why `3_checks` leaves the member id out when it
compares rows. With it, the 350 rows that were set aside would no longer match their originals
in bronze, and the check would fail for the wrong reason.

## What production would need

This is one person's project on the free edition. Before real claims could go through it:

- **Separate places.** Development, test and production each get a catalog, and best a workspace
  too. The code stays the same, because the catalog is already a parameter.
- **A job that isn't a person.** It would run as a service principal, and only that may write to
  the tables. Here it runs as me.
- **Files from the sender.** They would land in an S3 bucket that Unity Catalog reads through an
  external location. Here I upload them from my laptop.
- **Only new rows in silver.** Each run reads all of bronze again. That's fine for 73,590 rows,
  but a big table should only read what has come in since the last run.
- **Reviewed changes.** Grants and catalogs in Terraform, a pull request that runs the job on test
  data, and a deploy from the main branch.
- **A team that hears about it.** An alert that reaches more than one person, a limit on how long a
  run may take, and a page that says what to do when a file has no control total.
- **The rules for patient data.** An agreement with Databricks, the compliance security profile,
  and no notebook that shows single claims, because a run keeps what it printed. `2_silver` does
  that here, to learn from.
- **A month end with both reports.** Readers switch to the new one when its owner has agreed to
  every difference, and not before.

## Run it

The files, the old report and the tests need Python 3.9 or newer and nothing else:

```bash
python3 tools/make_claims.py
python3 old_report/run.py 2026-10
python3 -m unittest
```

The rest runs on Databricks. The free edition is enough. Install the
[Databricks command line tool](https://docs.databricks.com/aws/en/dev-tools/cli/install), sign
in, and upload the notebooks and the job:

```bash
databricks auth login
databricks bundle deploy
```

In the workspace, run `claims-lakehouse/files/notebooks/0_setup` once. It makes the catalog
`claims_dev` with its schemas and volumes. Then send the first six files, and run the job:

```bash
databricks fs cp -r data/landing dbfs:/Volumes/claims_dev/landing/files
databricks bundle run denial_report
```

For the access rules, make the groups `claims_analysts` and `claims_denial_team` in the
workspace settings, under Identity and access. Then run the notebook `access` once.
`access_test` tries every table as whoever runs it. To run it as someone else, make a service
principal in the same settings, add it to a group, and let a job run as it.

To see November arrive, run the old report for it and send the seventh file:

```bash
python3 old_report/run.py 2026-11
databricks fs cp -r data/later dbfs:/Volumes/claims_dev/landing/files
databricks bundle run denial_report
```
