# Databricks notebook source
# MAGIC %md
# MAGIC # Gold: the new denial report
# MAGIC
# MAGIC Denied claims by month, payer and reason. This is the table people read, and it replaces the
# MAGIC old report. It counts a claim once, as long as its newest answer is a denial.

# COMMAND ----------

from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "claims_dev")
catalog = dbutils.widgets.get("catalog")

reference = f"/Volumes/{catalog}/landing/files/reference"
claims = spark.table(f"{catalog}.silver.claims")
payers = spark.read.option("header", True).csv(f"{reference}/payers.csv")
codes = spark.read.option("header", True).csv(f"{reference}/denial_codes.csv")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Names for the codes
# MAGIC
# MAGIC Both joins are left joins, so a claim that names no payer stays in and shows up as Unknown.
# MAGIC The old report used an inner join there and lost those claims.
# MAGIC
# MAGIC The two lists are tiny. `broadcast` sends a copy of them to every machine, so the big table
# MAGIC doesn't have to move.

# COMMAND ----------

denied = (
    claims.where("status = 'DENIED'")
    .join(F.broadcast(payers), "payer_code", "left")
    .join(F.broadcast(codes), F.col("denial_code") == F.col("code"), "left")
)

report = denied.groupBy(
    F.date_format("service_date", "yyyy-MM").alias("month"),
    F.coalesce("payer", F.lit("Unknown")).alias("payer"),
    "denial_code",
    "reason",
).agg(
    F.count("*").alias("denied_claims"),
    F.sum("billed_amount").alias("denied_amount"),
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Replace the table
# MAGIC
# MAGIC The report is worked out from silver as a whole and replaces the old version in one step.
# MAGIC Someone who reads it at that moment sees either the old one or the new one, never a half.

# COMMAND ----------

table = f"{catalog}.gold.denials_by_month"
report.write.mode("overwrite").saveAsTable(table)

# COMMAND ----------

result = spark.table(table)
display(result.orderBy("month", "payer", "denial_code"))

total = result.agg(F.sum("denied_claims"), F.sum("denied_amount")).first()
print(f"{total[0]:,} denied claims, ${total[1]:,.2f}")
