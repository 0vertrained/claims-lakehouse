-- Databricks notebook source
-- MAGIC %md
-- MAGIC # Setup: a place for everything
-- MAGIC
-- MAGIC Run it once. Running it again changes nothing.
-- MAGIC
-- MAGIC | Here | What it is | Like |
-- MAGIC |---|---|---|
-- MAGIC | catalog | the top level, and where access rules start | a project in BigQuery |
-- MAGIC | schema | a group of tables | a dataset in BigQuery |
-- MAGIC | volume | a folder for files, with the same kind of access rules as a table | a bucket |

-- COMMAND ----------

CREATE WIDGET TEXT catalog DEFAULT 'claims_dev';

-- COMMAND ----------

CREATE CATALOG IF NOT EXISTS IDENTIFIER(:catalog)
  COMMENT 'Made-up insurance claims. A project for learning.';

-- COMMAND ----------

USE CATALOG IDENTIFIER(:catalog);

-- COMMAND ----------

CREATE SCHEMA IF NOT EXISTS landing COMMENT 'Files as they arrive';
CREATE SCHEMA IF NOT EXISTS bronze COMMENT 'Every row of every file, as it came';
CREATE SCHEMA IF NOT EXISTS silver COMMENT 'One checked row for each claim';
CREATE SCHEMA IF NOT EXISTS gold COMMENT 'The numbers people read';

-- COMMAND ----------

CREATE VOLUME IF NOT EXISTS landing.files COMMENT 'Where the files arrive';
CREATE VOLUME IF NOT EXISTS landing.memory COMMENT 'Which files the loader has already read';

-- COMMAND ----------

SHOW SCHEMAS;
