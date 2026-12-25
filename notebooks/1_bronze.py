# Databricks notebook source
# MAGIC %md
# MAGIC # Bronze: every file, once, as it came
# MAGIC
# MAGIC Auto Loader reads the folder where the claim files arrive. It keeps a list of the files it
# MAGIC has read, so a run only picks up what is new. That is the same idea as a Kafka consumer
# MAGIC group, which remembers how far it has read.
# MAGIC
# MAGIC Nothing is fixed here. Every column stays text, and the bad rows come in too. If a rule
# MAGIC further on turns out to be wrong, everything can be built again from this table.

# COMMAND ----------

from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "claims_dev")
catalog = dbutils.widgets.get("catalog")

files = f"/Volumes/{catalog}/landing/files/claims"
memory = f"/Volumes/{catalog}/landing/memory/bronze_claims"
table = f"{catalog}.bronze.claims"

# COMMAND ----------

# MAGIC %md
# MAGIC ## What to read
# MAGIC
# MAGIC This only describes the work. Nothing is read until something asks for the result, which
# MAGIC happens in the next cell. Two columns are added to every row: the file it came from, and
# MAGIC when it was loaded.

# COMMAND ----------

new_rows = (
    spark.readStream.format("cloudFiles")
    .option("cloudFiles.format", "csv")
    .option("cloudFiles.schemaLocation", memory)
    .option("header", "true")
    .load(files)
    .withColumn("_file", F.col("_metadata.file_name"))
    .withColumn("_loaded_at", F.current_timestamp())
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Load what is new, then stop
# MAGIC
# MAGIC `availableNow` means: take every file that is there now, then finish. So it runs like a
# MAGIC nightly job, not all day long. The checkpoint is the list of files already read.

# COMMAND ----------

load = (
    new_rows.writeStream.option("checkpointLocation", memory)
    .trigger(availableNow=True)
    .toTable(table)
)
load.awaitTermination()

# COMMAND ----------

# MAGIC %md
# MAGIC ## How many rows are there now?
# MAGIC
# MAGIC The table below has one line for each file. The total is printed under it.

# COMMAND ----------

rows = spark.table(table)
display(rows.groupBy("_file").agg(F.count("*").alias("rows")).orderBy("_file"))
print(f"{rows.count():,} rows in {table}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## What the loader remembers
# MAGIC
# MAGIC One line for each file, by its path. A file whose path is in this list is not read again.

# COMMAND ----------

display(
    spark.sql(f"SELECT path, commit_time FROM cloud_files_state('{memory}') ORDER BY path")
)
