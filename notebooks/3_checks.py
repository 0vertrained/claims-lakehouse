# Databricks notebook source
# MAGIC %md
# MAGIC # Checks: stop here if something is off
# MAGIC
# MAGIC This step builds nothing. It compares what came in with what came out. If one check fails,
# MAGIC the run stops, the report isn't rebuilt, and readers keep the last good numbers instead of
# MAGIC getting wrong ones. Tests do the same job in dbt.

# COMMAND ----------

from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "claims_dev")
catalog = dbutils.widgets.get("catalog")

landing = f"/Volumes/{catalog}/landing/files"
bronze = spark.table(f"{catalog}.bronze.claims")
set_aside = spark.table(f"{catalog}.silver.claims_set_aside")
claims = spark.table(f"{catalog}.silver.claims")

results = []  # for each check: its name, whether it passed, and what it found

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Where did every row go?
# MAGIC
# MAGIC Bronze has more rows than silver has claims, and each of the others has to be somewhere.
# MAGIC Take the three rows of claim `C000171`: one is in silver, one is the same denial sent
# MAGIC twice, and one is an older answer, because the payer paid later.

# COMMAND ----------

# Without the member id, because this step may only see *** there (see the notebook access).
columns = [name for name in bronze.columns if name != "member_id"]
usable = bronze.select(columns).exceptAll(set_aside.select(columns))
answers = usable.select("claim_id", F.col("answered_at").cast("timestamp")).distinct()
newest = answers.groupBy("claim_id").agg(F.max("answered_at").alias("answered_at"))

counts = [
    ("set aside, because nobody can use them", set_aside.count()),
    ("the same answer, sent twice", usable.count() - answers.count()),
    ("an older answer, because the claim has a newer one", answers.count() - newest.count()),
    ("in silver, one for each claim", claims.count()),
]
in_bronze, accounted_for = bronze.count(), sum(rows for _, rows in counts)

for where, rows in counts:
    print(f"{rows:>8,}  {where}")
print(f"{accounted_for:>8,}  together")
print(f"{in_bronze:>8,}  rows in bronze")

results.append(
    (
        "Every row is accounted for",
        accounted_for == in_bronze,
        f"{accounted_for:,} of {in_bronze:,}",
    )
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Is each claim there once, with its newest answer?
# MAGIC
# MAGIC The sum above can't show everything. One claim missing and another there twice would cancel
# MAGIC out.

# COMMAND ----------

twice = claims.count() - claims.select("claim_id").distinct().count()
results.append(("Each claim is there once", twice == 0, f"{twice:,} too many"))

not_newest = (
    newest.alias("n")
    .join(claims.alias("c"), "claim_id", "full")
    .where("NOT (n.answered_at <=> c.answered_at)")
    .count()
)
results.append(("Each claim shows its newest answer", not_newest == 0, f"{not_newest:,} don't"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Is each file complete?
# MAGIC
# MAGIC The sender says how many rows a file has and how much money is in them. Bronze has to agree.
# MAGIC The full join also finds a file without a control total, and a control total without a file.

# COMMAND ----------

control = (
    spark.read.option("header", True)
    .csv(f"{landing}/control")
    .select(
        "file",
        F.col("rows").cast("long").alias("rows_sent"),
        F.col("billed_total").cast("decimal(14, 2)").alias("money_sent"),
    )
)
loaded = bronze.groupBy(F.col("_file").alias("file")).agg(
    F.count("*").alias("rows_loaded"),
    F.sum(F.col("billed_amount").try_cast("decimal(10, 2)")).alias("money_loaded"),
)
files = loaded.join(control, "file", "full").withColumn(
    "agrees", F.expr("rows_loaded <=> rows_sent AND money_loaded <=> money_sent")
)
display(files.orderBy("file"))

off = [row["file"] for row in files.where("NOT agrees").orderBy("file").collect()]
results.append(("Each file matches its control total", not off, ", ".join(off) or "all of them"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Does each denial have a reason we know?

# COMMAND ----------

codes = spark.read.option("header", True).csv(f"{landing}/reference/denial_codes.csv")
denied = claims.where("status = 'DENIED'")

unknown = denied.join(codes, denied["denial_code"] == codes["code"], "left_anti").count()
results.append(("Each denial has a known reason", unknown == 0, f"{unknown:,} don't"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Pass or stop
# MAGIC
# MAGIC Raising an error is what makes the run fail, so that nothing after this step starts.

# COMMAND ----------

display(spark.createDataFrame(results, "check STRING, passed BOOLEAN, found STRING"))

failed = [f"{name} ({found})" for name, passed, found in results if not passed]
if failed:
    raise Exception("Stopped before the report was built. Failed: " + "; ".join(failed))
print("All checks passed. The report may be built.")
