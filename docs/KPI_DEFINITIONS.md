# Measurement contract

Windows include the start and exclude the next midnight after the last date. A February 21 → 20 report runs from January 21 through February 20. Calendar comparisons use the previous month. Custom ranges compare with the immediately preceding range of equal duration. Full history has no comparable prior period.

|Measure|Population and calculation|
|---|---|
|Created|Creation timestamp within window|
|Resolved|Resolution timestamp within window regardless of creation date|
|Open|Created before cutoff, unresolved or resolved on or after cutoff|
|Pending|Open subset currently labelled Pending. No historical status transitions are available|
|Burn rate|100 × resolutions / creations. Can exceed 100%|
|MTTA|Mean elapsed hours from creation to recorded first response for creations|
|MTTR|Mean elapsed hours from creation to resolution for resolutions|
|Response and resolution SLA|100 × Met / (Met + Breach) for creations, using outcomes known at snapshot|
|Audit|Mean of scored ticket percentages for creations|
|Reopen|Percentage of creations with positive reopen count among known counts|
|CSAT|Mean reported score from 1 to 5 for creations|
|Workload|Agent creations / all selected creations, expressed as a percentage|

Null durations and scores drop out of means. Zero denominators produce missing rates. Counts remain zero. Deltas are absolute, including percentage points. Historical owner, pending and filter attributes reflect the latest extract. Historical compliance is cohort performance at the snapshot, not a replay of prior knowledge.

Elapsed SLA hours run continuously. Business time counts only configured weekday intervals in IST excluding holidays. A single approved pause is clipped to each clock. Missing pause end means still paused. Exact target is compliant for completed events. Missing events are running until overdue. Unknown priorities have no applicable target. Age bands use inclusive upper bounds at 24, 48, 120, 240, 360 and 720 hours, then an unbounded final bucket.
