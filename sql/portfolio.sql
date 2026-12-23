-- 01 Created across the snapshot. Aggregate all rows, ignoring null observations.
SELECT count(*) AS value FROM tickets;

-- 02 Resolved across the snapshot. Aggregate all rows, ignoring null observations.
SELECT count(resolved) AS value FROM tickets;

-- 03 Open across the snapshot. Aggregate all rows, ignoring null observations.
SELECT sum(resolved is null) AS value FROM tickets;

-- 04 Pending across the snapshot. Aggregate all rows, ignoring null observations.
SELECT sum(resolved is null and status='Pending') AS value FROM tickets;

-- 05 Burn rate across the snapshot. Aggregate all rows, ignoring null observations.
SELECT 100.0*count(resolved)/nullif(count(*),0) AS value FROM tickets;

-- 06 MTTR across the snapshot. Aggregate all rows, ignoring null observations.
SELECT avg(resolution_h) AS value FROM tickets;

-- 07 MTTA across the snapshot. Aggregate all rows, ignoring null observations.
SELECT avg(response_h) AS value FROM tickets;

-- 08 Response SLA across the snapshot. Aggregate all rows, ignoring null observations.
SELECT 100.0*avg(case when response_sla in ('Met','Breach') then response_sla='Met' end) AS value FROM tickets;

-- 09 Resolution SLA across the snapshot. Aggregate all rows, ignoring null observations.
SELECT 100.0*avg(case when resolution_sla in ('Met','Breach') then resolution_sla='Met' end) AS value FROM tickets;

-- 10 Reopen rate across the snapshot. Aggregate all rows, ignoring null observations.
SELECT 100.0*avg(reopens>0) AS value FROM tickets;

-- 11 CSAT across the snapshot. Aggregate all rows, ignoring null observations.
SELECT avg(csat) AS value FROM tickets;

-- 12 Demand by client. Count assigned records and sort the busiest first.
SELECT client, count(*) AS volume FROM tickets GROUP BY client ORDER BY volume DESC;

-- 13 Demand by site. Count assigned records and sort the busiest first.
SELECT site, count(*) AS volume FROM tickets GROUP BY site ORDER BY volume DESC;

-- 14 Demand by workgroup. Count assigned records and sort the busiest first.
SELECT workgroup, count(*) AS volume FROM tickets GROUP BY workgroup ORDER BY volume DESC;

-- 15 Demand by technician. Count assigned records and sort the busiest first.
SELECT technician, count(*) AS volume FROM tickets GROUP BY technician ORDER BY volume DESC;

-- 16 Demand by ticket_type. Count assigned records and sort the busiest first.
SELECT ticket_type, count(*) AS volume FROM tickets GROUP BY ticket_type ORDER BY volume DESC;

-- 17 Demand by priority. Count assigned records and sort the busiest first.
SELECT priority, count(*) AS volume FROM tickets GROUP BY priority ORDER BY volume DESC;

-- 18 Demand by category. Count assigned records and sort the busiest first.
SELECT category, count(*) AS volume FROM tickets GROUP BY category ORDER BY volume DESC;

-- 19 Demand by sub_category. Count assigned records and sort the busiest first.
SELECT sub_category, count(*) AS volume FROM tickets GROUP BY sub_category ORDER BY volume DESC;

-- 20 Demand by weekday. Count assigned records and sort the busiest first.
SELECT weekday, count(*) AS volume FROM tickets GROUP BY weekday ORDER BY volume DESC;

-- 21 Demand by hour. Count assigned records and sort the busiest first.
SELECT hour, count(*) AS volume FROM tickets GROUP BY hour ORDER BY volume DESC;

-- 22 Demand by source. Count assigned records and sort the busiest first.
SELECT source, count(*) AS volume FROM tickets GROUP BY source ORDER BY volume DESC;

-- 23 Demand by created_month. Count assigned records and sort the busiest first.
SELECT created_month, count(*) AS volume FROM tickets GROUP BY created_month ORDER BY volume DESC;

-- 24 Backlog ageing. Restrict buckets to unresolved tickets.
SELECT bucket,count(*) FROM tickets WHERE resolved IS NULL GROUP BY bucket;

-- 25 Repeat incidents. Rank subjects with more than one occurrence.
SELECT subject,count(*) AS n FROM tickets WHERE ticket_type='Incident' GROUP BY subject HAVING count(*)>1 ORDER BY n DESC LIMIT 10;

-- 26 Monthly change. Compare demand with the previous populated month using lag.
WITH m AS (SELECT created_month AS month,count(*) AS n FROM tickets GROUP BY 1)
SELECT month,n,n-lag(n) OVER (ORDER BY month) AS delta FROM m;

-- 27 Cumulative intake. Sum each month through the current row.
SELECT created_month,sum(count(*)) OVER (ORDER BY created_month) AS running
FROM tickets GROUP BY created_month;

-- 28 Workload leaders. Rank agents within each queue by assignment volume.
SELECT workgroup,technician,count(*) AS n,dense_rank() OVER (PARTITION BY workgroup ORDER BY count(*) DESC) AS position
FROM tickets GROUP BY workgroup,technician;

-- 29 Breach Pareto. Divide the running count by all missed resolution targets.
WITH m AS (SELECT category,count(*) AS n FROM tickets WHERE resolution_sla='Breach' GROUP BY category)
SELECT category,n,100.0*sum(n) OVER (ORDER BY n DESC,category)/sum(n) OVER () AS cumulative FROM m;

-- 30 Flow reconciliation. Join independent creation and resolution event totals to the union of months.
WITH c AS (SELECT created_month AS m,count(*) AS n FROM tickets GROUP BY 1),
r AS (SELECT resolved_month AS m,count(*) AS n FROM tickets WHERE resolved IS NOT NULL GROUP BY 1),
months AS (SELECT m FROM c UNION SELECT m FROM r)
SELECT m,coalesce(c.n,0),coalesce(r.n,0) FROM months LEFT JOIN c USING(m) LEFT JOIN r USING(m) ORDER BY m;

-- 31 Audit interventions. Join reviews to their current technician.
SELECT t.technician,o.parameter,count(*) FROM tickets t JOIN overrides o USING(ticket_id) GROUP BY 1,2;

-- 32 Elapsed ageing. Convert fractional Julian days to hours at the snapshot.
SELECT ticket_id,24*(julianday(snapshot)-julianday(created)) AS hours FROM tickets WHERE resolved IS NULL;

-- 33 Overdue work. Compare open action deadlines with local date.
SELECT action_id,owner FROM actions WHERE status!='Complete' AND date(target)<date('now','localtime');

-- 34 Custom cycles. Shift dates by twenty days then label by ending month.
SELECT strftime('%Y-%m',created,'-20 days','start of month','+1 month') AS cycle,count(*) FROM tickets GROUP BY cycle;
