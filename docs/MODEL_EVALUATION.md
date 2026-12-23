# Synthetic validation

Use Predictive Analytics with Full history, default SLA policy and no filters. The split is the 80th percentile of creation time. Training requires resolution before that boundary. Testing uses later creations with decided outcomes. The encoder fits only training rows. Features assumed known at creation are client, site, type, initial priority, impact, urgency, source, weekday and hour. Mutable fields must come from intake snapshots for real use.

| Model    |   Train |   Test |   Accuracy |   Precision |   Recall |     F1 |   ROC_AUC |   PR_AUC | Matrix                     |
|:---------|--------:|-------:|-----------:|------------:|---------:|-------:|----------:|---------:|:---------------------------|
| Logistic |   20014 |   5132 |     0.6867 |      0.5154 |   0.1955 | 0.2834 |    0.6309 |   0.4316 | [[3206, 299], [1309, 318]] |
| Forest   |   20014 |   5132 |     0.6886 |      0.5275 |   0.1709 | 0.2581 |    0.6267 |   0.4347 | [[3256, 249], [1349, 278]] |
| Boosting |   20014 |   5132 |     0.6886 |      0.5287 |   0.1641 | 0.2505 |    0.6329 |   0.4448 | [[3267, 238], [1360, 267]] |

Matrix order is [[TN, FP], [FN, TP]]. Threshold 0.50. PR area uses trapezoidal integration. The queue displays boosting probabilities for running resolution clocks. At 16.41% recall the model misses most breaches. Never use its output to suppress escalation. Impurity importance measures model usage, not causality. These probabilities are uncalibrated. Synthetic patterns, missing labels, cohort filtering and duplicate events limit generalization.

The final 30 observed calendar days are held out for volume evaluation. Prior eight-week weekday means produced MAE 14.93 and RMSE 17.41 tickets/day. A flat trailing 28-day mean produced MAE 26.51 and RMSE 38.84. The next 30 days use refitted history through the last creation. Interior empty dates count as zero. There is no holiday or outage adjustment.
