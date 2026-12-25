# Databricks notebook source
# MAGIC %md
# MAGIC # Silver: one checked row for each claim
# MAGIC
# MAGIC A row in bronze is one **answer** from a payer. A row in silver is one **claim**, as it
# MAGIC stands now. Four steps lead from one to the other:
# MAGIC
# MAGIC 1. Set aside the rows nobody can use, with the reason.
# MAGIC 2. Give every column its type.
# MAGIC 3. Keep the newest answer to each claim.
# MAGIC 4. Merge those into the table: update what has changed, add what is new.

# COMMAND ----------

from delta.tables import DeltaTable
from pyspark.sql import Window
from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "claims_dev")
catalog = dbutils.widgets.get("catalog")

bronze = spark.table(f"{catalog}.bronze.claims")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Look at one claim first
# MAGIC
# MAGIC Bronze has three rows for this claim. Two of them are the same answer, sent twice: the same
# MAGIC claim, answered at the same moment. The third is a new answer: the payer has paid.
# MAGIC
# MAGIC So `claim_id` names a claim, and `claim_id` with `answered_at` names one answer to it.

# COMMAND ----------

display(bronze.where("claim_id = 'C000171'").orderBy("answered_at"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Set aside what nobody can use
# MAGIC
# MAGIC These rows aren't thrown away. They go to a table of their own, just as they came, with the
# MAGIC reason, so that someone can ask the sender about them. That table is built anew each time.
# MAGIC
# MAGIC `try_cast` gives an empty value where the text doesn't fit the type. A plain `cast` would
# MAGIC stop the job at the first `n/a`.

# COMMAND ----------

amount = F.col("billed_amount").try_cast("decimal(10, 2)")
service_date = F.col("service_date").try_cast("date")
answered_at = F.col("answered_at").try_cast("timestamp")
known_status = F.col("status").eqNullSafe("PAID") | F.col("status").eqNullSafe("DENIED")

reason = (
    F.when(F.col("claim_id").isNull(), "no claim id")
    .when(amount.isNull(), "the amount is not a number")
    .when(service_date.isNull() | answered_at.isNull(), "a date is missing or wrong")
    .when(~known_status, "neither PAID nor DENIED")
)
checked = bronze.withColumn("reason", reason)

set_aside = checked.where("reason IS NOT NULL")
set_aside.write.mode("overwrite").saveAsTable(f"{catalog}.silver.claims_set_aside")

display(spark.table(f"{catalog}.silver.claims_set_aside").groupBy("reason").count())

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Types
# MAGIC
# MAGIC Dates become dates, and money becomes a decimal, which keeps every cent. A float wouldn't.

# COMMAND ----------

usable = checked.where("reason IS NULL").select(
    "claim_id",
    "member_id",
    "payer_code",
    service_date.alias("service_date"),
    amount.alias("billed_amount"),
    "status",
    "denial_code",
    answered_at.alias("answered_at"),
    "_file",
    "_loaded_at",
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. The newest answer to each claim
# MAGIC
# MAGIC Number the answers of each claim from newest to oldest, and keep number 1. In SQL this is
# MAGIC `row_number() over (partition by claim_id order by answered_at desc)`.
# MAGIC
# MAGIC An answer that was sent twice has the same time in both rows. Only one of them can be
# MAGIC number 1, so this step also gets rid of the repeats.

# COMMAND ----------

newest_first = Window.partitionBy("claim_id").orderBy(F.desc("answered_at"), F.desc("_file"))
newest = usable.withColumn("place", F.row_number().over(newest_first)).where("place = 1").drop("place")

display(newest.where("claim_id = 'C000171'"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Merge
# MAGIC
# MAGIC For each claim: if it's already in the table, update it, but only when this answer is newer.
# MAGIC If it isn't there yet, add it. So running this twice changes nothing the second time, and
# MAGIC an old answer that arrives late can't undo a newer one.

# COMMAND ----------

spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {catalog}.silver.claims (
        claim_id      STRING NOT NULL,
        member_id     STRING,
        payer_code    STRING COMMENT 'Empty when the claim names no payer',
        service_date  DATE,
        billed_amount DECIMAL(10, 2),
        status        STRING COMMENT 'PAID or DENIED, as of the newest answer',
        denial_code   STRING,
        answered_at   TIMESTAMP COMMENT 'When the payer gave this answer',
        _file         STRING COMMENT 'The file this answer came in',
        _loaded_at    TIMESTAMP
    )
    COMMENT 'One checked row for each claim, as it stands now'
""")

(
    DeltaTable.forName(spark, f"{catalog}.silver.claims")
    .alias("old")
    .merge(newest.alias("new"), "old.claim_id = new.claim_id")
    .whenMatchedUpdateAll(condition="new.answered_at > old.answered_at")
    .whenNotMatchedInsertAll()
    .execute()
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## What the merge did
# MAGIC
# MAGIC Delta keeps a history of every change to a table, with the numbers.

# COMMAND ----------

last = spark.sql(f"DESCRIBE HISTORY {catalog}.silver.claims LIMIT 1").first()["operationMetrics"]
print(f"added:   {int(last['numTargetRowsInserted']):,}")
print(f"updated: {int(last['numTargetRowsUpdated']):,}")
print(f"bronze has {bronze.count():,} rows, silver has {spark.table(f'{catalog}.silver.claims').count():,} claims")
