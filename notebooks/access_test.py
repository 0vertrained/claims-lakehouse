# Databricks notebook source
# MAGIC %md
# MAGIC # Try the rules
# MAGIC
# MAGIC Tries to read every table as whoever runs this, and says what happened. The owner can read
# MAGIC everything, so it only proves something when somebody else runs it.

# COMMAND ----------

dbutils.widgets.text("catalog", "claims_dev")
catalog = dbutils.widgets.get("catalog")

tables = [
    "bronze.claims",
    "silver.claims",
    "silver.claims_set_aside",
    "gold.denials_by_month",
    "gold.report_differences",
]
found = []

# COMMAND ----------

for group in ("claims_analysts", "claims_denial_team"):
    member = spark.sql(f"SELECT is_account_group_member('{group}')").first()[0]
    found.append(f"{'is in' if member else 'is not in'} {group}")

# COMMAND ----------

try:
    dbutils.fs.ls(f"/Volumes/{catalog}/landing/files")
    found.append("can read    landing files")
except Exception:
    found.append("is refused  landing files")

for table in tables:
    try:
        row = spark.table(f"{catalog}.{table}").first()
        member = f", member id shows as {row['member_id']}" if "member_id" in row else ""
        found.append(f"can read    {table}{member}")
    except Exception as error:
        refused = "PERMISSION" in str(error) or "privilege" in str(error).lower()
        found.append(f"{'is refused ' if refused else 'has an error with'} {table}")

print("\n".join(found))

# COMMAND ----------

dbutils.notebook.exit("\n".join(found))
