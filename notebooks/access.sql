-- Databricks notebook source
-- MAGIC %md
-- MAGIC # Who may read what
-- MAGIC
-- MAGIC | | landing and bronze | silver | gold |
-- MAGIC |---|---|---|---|
-- MAGIC | `claims_analysts` read the report | no | no | yes |
-- MAGIC | `claims_denial_team` follow up on single denials | no | yes, with member ids | yes |
-- MAGIC | everyone else | no | no | no |
-- MAGIC
-- MAGIC Run it once, after the job has run for the first time. It isn't part of the job, because a
-- MAGIC job that loads data shouldn't be able to hand out access.
-- MAGIC
-- MAGIC Access goes to groups and never to a single person. When someone changes teams, only the
-- MAGIC group changes.

-- COMMAND ----------

CREATE WIDGET TEXT catalog DEFAULT 'claims_dev';

-- COMMAND ----------

USE CATALOG IDENTIFIER(:catalog);

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## Tables
-- MAGIC
-- MAGIC Reading a table takes three rights: `USE CATALOG`, `USE SCHEMA` and `SELECT`. A grant on a
-- MAGIC schema covers all its tables, including those that are added later.

-- COMMAND ----------

GRANT USE CATALOG ON CATALOG IDENTIFIER(:catalog) TO `claims_analysts`;
GRANT USE SCHEMA, SELECT ON SCHEMA gold TO `claims_analysts`;

-- COMMAND ----------

GRANT USE CATALOG ON CATALOG IDENTIFIER(:catalog) TO `claims_denial_team`;
GRANT USE SCHEMA, SELECT ON SCHEMA silver TO `claims_denial_team`;
GRANT USE SCHEMA, SELECT ON SCHEMA gold TO `claims_denial_team`;

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## Member ids
-- MAGIC
-- MAGIC A member id stands for a person. The report has none, because it only holds totals. In
-- MAGIC silver the denial team sees them. Everyone else gets `***`, even the owner of the table.
-- MAGIC
-- MAGIC The mask is a small function. Databricks runs it each time someone reads the column.

-- COMMAND ----------

CREATE OR REPLACE FUNCTION silver.show_member(member_id STRING)
  RETURNS STRING
  COMMENT 'The member id for the denial team, *** for everyone else'
  RETURN CASE WHEN is_account_group_member('claims_denial_team') THEN member_id ELSE '***' END;

-- COMMAND ----------

ALTER TABLE silver.claims ALTER COLUMN member_id SET MASK silver.show_member;
ALTER TABLE silver.claims_set_aside ALTER COLUMN member_id SET MASK silver.show_member;

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## What you see now

-- COMMAND ----------

SELECT claim_id, member_id, status, billed_amount FROM silver.claims ORDER BY claim_id LIMIT 5;

-- COMMAND ----------

SHOW GRANTS ON SCHEMA gold;

-- COMMAND ----------

SHOW GRANTS ON SCHEMA silver;
