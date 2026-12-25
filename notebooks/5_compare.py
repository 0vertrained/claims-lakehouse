# Databricks notebook source
# MAGIC %md
# MAGIC # Compare: the old report and the new one, side by side
# MAGIC
# MAGIC Both read the same files. They don't agree, and they shouldn't, because the old report has
# MAGIC faults. But every difference needs a cause, and one without a cause stops the run.
# MAGIC
# MAGIC Moving a report and fixing it are two steps. So this notebook first repeats the old report,
# MAGIC faults included, and shows that it gets the same numbers. Then it explains what has changed.

# COMMAND ----------

from pyspark.sql import Window
from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "claims_dev")
catalog = dbutils.widgets.get("catalog")

landing = f"/Volumes/{catalog}/landing/files"
bronze = spark.table(f"{catalog}.bronze.claims")
claims = spark.table(f"{catalog}.silver.claims")
new = spark.table(f"{catalog}.gold.denials_by_month")
payers = spark.read.option("header", True).csv(f"{landing}/reference/payers.csv")

line = ["month", "payer", "denial_code"]  # what one line of the report stands for

# COMMAND ----------

# MAGIC %md
# MAGIC ## The old report, as it was saved
# MAGIC
# MAGIC It has to cover the same files, so this takes the one for the newest month in bronze.

# COMMAND ----------

through = bronze.agg(F.max(F.regexp_extract("_file", r"\d{4}-\d{2}", 0))).first()[0]
old = (
    spark.read.option("header", True)
    .csv(f"{landing}/old_report/denials_through_{through}.csv")
    .select(
        *line,
        F.col("denied_claims").cast("long").alias("old_claims"),
        F.col("denied_amount").cast("decimal(14, 2)").alias("old_amount"),
    )
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Every denial, and what each report does with it
# MAGIC
# MAGIC The old report counts each denial row whose payer it knows. The new one counts a claim once,
# MAGIC if its newest answer is a denial. Where they part, the cause says why.

# COMMAND ----------

amount = F.col("billed_amount").try_cast("decimal(10, 2)")
now = claims.select(
    "claim_id", F.col("status").alias("status_now"), F.col("answered_at").alias("newest_answer")
)
same_answer = Window.partitionBy("claim_id", "answered_at").orderBy("_file")

denials = (
    bronze.where("status = 'DENIED'")
    .withColumn("copy", F.row_number().over(same_answer))
    .join(F.broadcast(payers), "payer_code", "left")
    .join(now, "claim_id", "left")
    .withColumn(
        "cause",
        F.when(F.col("claim_id").isNull() | amount.isNull(), "Not usable")
        .when(F.col("status_now") == "PAID", "Paid later")
        .when(F.col("answered_at").try_cast("timestamp") < F.col("newest_answer"), "Denied again")
        .when(F.col("copy") > 1, "In the file twice")
        .when(F.col("payer").isNull(), "No payer"),
    )
    .select(
        F.substring("service_date", 1, 7).alias("month"),
        F.coalesce("payer", F.lit("Unknown")).alias("payer"),
        "denial_code",
        F.coalesce(amount, F.lit(0)).alias("amount"),
        F.col("payer").isNotNull().alias("old_counts_it"),
        (F.col("cause").isNull() | (F.col("cause") == "No payer")).alias("new_counts_it"),
        "cause",
    )
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Do I understand the old report?
# MAGIC
# MAGIC Yes, if the rows I say it counts give exactly the numbers it saved, line by line.

# COMMAND ----------

repeated = (
    denials.where("old_counts_it")
    .groupBy(*line)
    .agg(F.count("*").alias("my_claims"), F.sum("amount").alias("my_amount"))
)
misread = (
    old.join(repeated, line, "full")
    .where("NOT (old_claims <=> my_claims AND old_amount <=> my_amount)")
    .count()
)
print(f"{old.count()} lines in the old report, {misread} that I can't repeat")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. What has changed, and why?
# MAGIC
# MAGIC Each denial that only one of the two counts, by line and cause. This is saved, so that the
# MAGIC owner of the report can look anything up.

# COMMAND ----------

change = F.col("new_counts_it").cast("int") - F.col("old_counts_it").cast("int")
differences = (
    denials.withColumn("change", change)
    .where("change <> 0")
    .groupBy(*line, "cause")
    .agg(F.sum("change").alias("claims"), F.sum(F.col("change") * F.col("amount")).alias("amount"))
)
differences.write.mode("overwrite").saveAsTable(f"{catalog}.gold.report_differences")
differences = spark.table(f"{catalog}.gold.report_differences")

before = old.agg(F.sum("old_claims"), F.sum("old_amount")).first()
after = new.agg(F.sum("denied_claims"), F.sum("denied_amount")).first()
causes = differences.groupBy("cause").agg(F.sum("claims"), F.sum("amount")).orderBy(F.sum("claims"))

print(f"{before[0]:>8,}  {before[1]:>15,.2f}  the old report, through {through}")
for cause, count, dollars in causes.collect():
    print(f"{count:>+8,}  {dollars:>+15,.2f}  {cause}")
print(f"{after[0]:>8,}  {after[1]:>15,.2f}  the new report")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Does that explain every line?
# MAGIC
# MAGIC Old plus changes has to give new, for each month, payer and reason. Totals alone prove
# MAGIC little, because two mistakes can cancel out in them.

# COMMAND ----------

changes = differences.groupBy(*line).agg(
    F.sum("claims").alias("changed_claims"), F.sum("amount").alias("changed_amount")
)
unexplained = (
    old.join(changes, line, "full")
    .join(new.drop("reason"), line, "full")
    .na.fill(0)
    .where(
        "old_claims + changed_claims <> denied_claims"
        " OR old_amount + changed_amount <> denied_amount"
    )
)
left = unexplained.count()
print(f"{new.count()} lines in the new report, {left} with a difference nobody can explain")

if misread or left:
    display(unexplained)
    raise Exception(
        f"The two reports don't add up: {misread} lines of the old report can't be repeated, "
        f"and {left} lines have a difference without a cause."
    )
