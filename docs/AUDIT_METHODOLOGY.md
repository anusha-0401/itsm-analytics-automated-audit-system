# Audit decisions

The reference catalogue in src/demo.py maps exact items to type, category, sub-category and workgroup. Missing required classifications fail. Unknown items go to manual review. No keyword inference determines these four results. Expected priority is P followed by min(4, impact + urgency − 1). Invalid inputs require review.

Each clock contributes a pass or failure only when decided. Resolved tickets need remarks. Blank and configured weak responses fail quality. Short ambiguous notes require review. Longer text passes the length screen, which cannot establish technical accuracy. Closed records require resolution, closure and nontrivial evidence. Matching client, site, timestamp and nonempty description flags both records for review. Unknown descriptions also require review. Positive reopen counts fail.

The ticket score divides passing weight by total Met and Not Met weight. Manual Review Required and Not Applicable contribute no weight. Coverage divides decided checks by all applicable checks. The dashboard averages ticket-level percentages. Rule compliance uses decided counts. Confidence values in config/audit.yml distinguish unknown, heuristic, catalogue and direct evidence. They are judgement labels rather than estimated accuracy.

Select a parameter and ticket in Automated Audit, inspect the evidence and save a verdict. The latest override wins for that ticket and rule. Import clears overrides. Review exports include verdicts, the selected confidence and ticket evidence. The parameter summary supplies recommended interventions. Versioned reviewer history would be necessary for a regulated audit.

## Raw workbook PowerPoint workflow

Slide 20 uses all unique tickets resolved in the selected calendar month, including service requests. This is a separate evidence screen from the synthetic dashboard rules and the prior manually sampled audit. Each decided check counts once. The overall and technician rates divide passing decisions by all passes and failures in scope. Coverage divides decisions by applicable checks. A ticket may have both failures and review flags. Human review and N/A contribute no points to the score.

|Check|Automated decision|
|---|---|
|Note present|Blank text fails after markup and punctuation removal.|
|Note detail|A missing note is already counted above. Generic or short notes fail the configured minimum. Identical notes, uncertain outcomes and notes without outcome language require review.|
|Response and resolution SLA|Use each recorded SLA decision. Missing decisions are excluded. Unfamiliar values require review.|
|Type valid|Incident or service request is recognized. Missing values fail.|
|Category filled|Require a populated category.|
|Subcategory and item|Require both. For either catalogue relationship, flag unusual pairings when at least 20 observations share the parent and at least 95% agree on the associated value.|
|Interaction log|Positive agent interaction count confirms a record exists. Otherwise review the conversation.|
|Priority inputs|Check that priority, impact and urgency are present and recognizable.|

The workbook includes all ticket verdicts, the combined exception queue, per-check actions and technician denominators. It excludes raw notes and requester contact information. The private file still contains technician names and ticket IDs. Missing optional input columns route to review. Confirm the substantive correctness of diagnoses, conversations, priorities and catalogue choices against approved evidence before using results in personnel decisions.
