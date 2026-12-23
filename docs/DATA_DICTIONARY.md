# Ticket schema

Upload CSV or first worksheet of XLSX. Map the six required columns ticket_id, created, client, status, priority and ticket_type. Times with no offset are UTC. Stored times are IST without offset. IDs are text. The first valid row per ID survives.

|Fields|Meaning|
|---|---|
|ticket_id, client, site|Service identifier and fictional account and location|
|created, first_response, resolved, closed|Lifecycle events. Invalid optional events become missing|
|pause_start, pause_end|Approved SLA exclusion interval|
|ticket_type, subject, description|Incident or Request, short title and detailed narrative|
|category, sub_category, item|Catalogue hierarchy. Item drives reference checks|
|priority, severity|P1–P4 and S1–S3, lower number means greater importance|
|impact, urgency|Integers 1–3 used in priority calculation|
|status, technician, workgroup|Current state, agent and queue|
|remarks, pending_reason, root_cause|Resolution evidence, blocker and recorded cause|
|reopens, csat, source|Reopen count, optional rating and intake channel|
|response_target, resolution_target|Policy hours recalculated during ETL|
|response_sla, resolution_sla|Met, Breach, Running or Not Applicable|
|response_remaining, resolution_remaining|Hours before target, negative when missed|
|snapshot, created_month, resolved_month, week, weekday, hour|Extract cutoff, event months and local creation dimensions|
|response_h, resolution_h, age_h, bucket|Elapsed durations and ageing group|
|duplicate, audit_score, coverage|Candidate flag and two computed percentages. Scores are derived at runtime|

The generator uses seed 42, synthetic asset numbers, three clients, six sites, twelve technicians and ten catalogue items. Some duplicate pairs may be separated in the 250-row sample. Synthetic SLA labels use the January 1, 2026 cutoff. Reimport uses the import time instead.
