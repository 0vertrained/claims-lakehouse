# What ran on Databricks

All of this ran on December 24, 2026, on Databricks' free edition, on AWS, with serverless
compute. What the runs printed is in [results/2026-12-24](results/2026-12-24).

## The runs

In the catalog `claims_dev`:

| What ran | Took | What came out |
|---|---|---|
| `1_bronze` by hand, twice | | 63,000 rows from six files, then nothing new |
| `2_silver` by hand, twice | | 60,000 claims added, then nothing changed |
| `3_checks` and `4_gold` by hand | | All checks passed, 5,760 denied claims in the report |
| The job, with no new file | 90 s | All five steps passed, the same report |
| The access test, as an analyst | 19 s | Could read the report, refused everything else |
| The job, with November's file | 98 s | All five steps passed, 6,672 denied claims |
| The access test, on the denial team too | | Could also read silver, with real member ids |

In a test catalog that has been deleted since:

| What ran | Took | What came out |
|---|---|---|
| The job from nothing, with all seven files | 130 s | All five steps passed, the same report as above |
| The job, after October was sent again under another name | 64 s | The checks stopped it |
| The job, after that copy was taken out | 92 s | All five steps passed |

## The old report and the new one

Both read the same files. Every difference has a cause, for each month, payer and reason:

| Denied claims | Through October | Through November |
|---|---:|---:|
| The old report | 8,214 | 9,625 |
| Paid later | -1,449 | -1,748 |
| Denied again, and counted each time | -965 | -1,159 |
| Not usable | -90 | -105 |
| In the file twice | -22 | -25 |
| No payer, so the old report lost them | +72 | +84 |
| **The new report** | **5,760** | **6,672** |

In dollars, the old report said 5,132,089.86 through November, and the new one says
3,603,773.28.

The gap is this big because the faults were put into the files on purpose. It says nothing about
real claims.

## When November arrived

- Bronze got 10,590 rows and silver 10,000 new claims. Another 480 claims were updated with a
  newer answer.
- The file also held 10 old denials of claims that had been paid since. All 10 stayed paid.
- In the report, 24 lines for November were added and 20 of October's 24 lines changed. May to
  September stayed exactly as they were.

## When a file was sent twice

October came again as `claims_2026-10_again.csv`, with the same 10,580 rows.

- Bronze loaded it, because Auto Loader knows a file by its path.
- Silver didn't change. It still had 70,000 claims, each with its newest answer.
- The checks failed, because no control total came with that file. The report wasn't built
  again and kept its last good numbers. An email said that the run had failed.
- After the copy's rows were deleted from bronze and the file from the folder, the next run
  passed.

## Who could read what

A service principal ran `access_test`, so that it wasn't the owner who tried the rules:

| | In `claims_analysts` | Also in `claims_denial_team` |
|---|---|---|
| The files | refused | refused |
| Bronze | refused | refused |
| Silver | refused | could read it, with real member ids |
| The report | could read it | could read it |

I own the tables, but I'm not on the denial team, so in silver I see `***` for every member id.

## What this doesn't show

- The free edition only has serverless compute. No cluster was sized or set up.
- 73,590 rows are few. None of this says how it would do with a hundred million.
- The schedule is paused, so every run was started by hand.
- One person built it and nobody else has used it. It has never been in production.
