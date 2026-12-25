-- Denied claims by month, payer and reason: the old report.
--
-- It stands in for a report that ran for years in SSRS or Excel. It is written the way such
-- reports often are, faults included, and README.md lists them. Don't fix them here: the new
-- report has to explain every difference to this one first.
SELECT
    substr(c.service_date, 1, 7)                  AS month,
    p.payer                                       AS payer,
    c.denial_code                                 AS denial_code,
    count(*)                                      AS denied_claims,
    round(sum(CAST(c.billed_amount AS REAL)), 2)  AS denied_amount
FROM claims AS c
JOIN payers AS p ON p.payer_code = c.payer_code
WHERE c.status = 'DENIED'
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3
