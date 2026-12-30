import numpy as np
import pandas as pd

# 1. Resolve OPP_ISWON and OPP_ISCLOSED directly (with case-insensitive fallback)
df_eval = df_new.copy()
col_map = {c.lower().strip(): c for c in df_eval.columns}
won_col = "OPP_ISWON" if "OPP_ISWON" in df_eval.columns else col_map.get("opp_iswon")
closed_col = "OPP_ISCLOSED" if "OPP_ISCLOSED" in df_eval.columns else col_map.get("opp_isclosed")

if not won_col or not closed_col:
    raise KeyError(
        f"Missing OPP_ISWON/OPP_ISCLOSED. Matching cols: "
        f"{[c for c in df_eval.columns if any(k in c.lower() for k in ('opp', 'won', 'closed'))]}"
    )


def to_bool_mask(series):
    if series.dtype == bool:
        return series
    return (
        series.astype(str)
        .str.strip()
        .str.lower()
        .isin({"1", "1.0", "true", "t", "yes", "y"})
    )


# Deal is won and successfully closed only when BOTH are true
df_eval["ACTUAL_WON_CLOSED"] = (
    to_bool_mask(df_eval[won_col]) & to_bool_mask(df_eval[closed_col])
).astype(int)

# 2. Bucket-level summary: total leads, predicted conversions, actual won+closed, actual rate, mean predicted prob
bucket_order = ["High", "Medium", "Low", "Unknown"]
present_buckets = [b for b in bucket_order if b in df_eval["LEAD_BUCKET"].dropna().unique()]
bucket_summary = (
    df_eval.groupby("LEAD_BUCKET", dropna=False)
    .agg(
        Total_Leads=("LEAD_BUCKET", "size"),
        Predicted_Conversions=("PREDICTED_CONVERSION", "sum"),
        Actual_Won_Closed=("ACTUAL_WON_CLOSED", "sum"),
        Actual_Conversion_Rate=("ACTUAL_WON_CLOSED", "mean"),
        Mean_Predicted_Prob=("PROBABILITY_OF_CONVERSION", "mean"),
        Median_Predicted_Prob=("PROBABILITY_OF_CONVERSION", "median"),
    )
    .reindex(present_buckets)
)

total_actual_wins = df_eval["ACTUAL_WON_CLOSED"].sum()
bucket_summary["Share_of_Actual_Wins_%"] = np.where(
    total_actual_wins > 0,
    bucket_summary["Actual_Won_Closed"] / total_actual_wins * 100,
    0.0,
)
bucket_summary["Actual_Conversion_Rate_%"] = bucket_summary["Actual_Conversion_Rate"] * 100
bucket_summary["Mean_Predicted_Prob_%"] = bucket_summary["Mean_Predicted_Prob"] * 100
bucket_summary["Calibration_Gap_pp"] = (
    bucket_summary["Mean_Predicted_Prob_%"] - bucket_summary["Actual_Conversion_Rate_%"]
)

display_cols = [
    "Total_Leads",
    "Predicted_Conversions",
    "Actual_Won_Closed",
    "Share_of_Actual_Wins_%",
    "Mean_Predicted_Prob_%",
    "Actual_Conversion_Rate_%",
    "Calibration_Gap_pp",
]
print("=== LEAD BUCKET: PREDICTED VS ACTUAL WON & CLOSED ===")
print(bucket_summary[display_cols].round(2).to_string())

# 3. Cross-tab: Predicted Conversion (0/1) x Actual Won & Closed (0/1) inside each bucket
print("\n=== BUCKET x PREDICTION vs ACTUAL (CONFIDENCE CHECK) ===")
ct = pd.crosstab(
    index=[df_eval["LEAD_BUCKET"], df_eval["PREDICTED_CONVERSION"]],
    columns=df_eval["ACTUAL_WON_CLOSED"],
    rownames=["LEAD_BUCKET", "PREDICTED_CONVERSION"],
    colnames=["ACTUAL_WON_CLOSED"],
    margins=True,
)
print(ct.to_string())

# 4. Convincing "High" bucket check (true positives & win rate inside High)
high_df = df_eval[df_eval["LEAD_BUCKET"] == "High"]
if len(high_df) > 0:
    high_convincing_wins = int(
        ((high_df["PREDICTED_CONVERSION"] == 1) & (high_df["ACTUAL_WON_CLOSED"] == 1)).sum()
    )
    high_total_wins = int(high_df["ACTUAL_WON_CLOSED"].sum())
    high_actual_rate = high_df["ACTUAL_WON_CLOSED"].mean() * 100
    high_pred_prob = high_df["PROBABILITY_OF_CONVERSION"].mean() * 100
    print(
        f"\nHigh bucket summary: {high_convincing_wins}/{high_total_wins} actual won+closed "
        f"were also predicted=1 (out of {len(high_df)} High leads); "
        f"actual={high_actual_rate:.2f}% vs mean pred={high_pred_prob:.2f}%"
    )
    
--------------------

import numpy as np
import pandas as pd

camp_col = catftr[0]
summary = (
    X.assign(y=np.asarray(y).ravel())
    .groupby(camp_col, observed=False)["y"]
    .agg(n="size", n_pos="sum")
    .reset_index()
)

if "encoders" in globals() and camp_col in encoders:
  le = encoders[camp_col]
  # Handle integer-encoded values safely
  idx = summary[camp_col].astype(int)
  valid = (idx >= 0) & (idx < len(le.classes_))
  summary["CAMPAIGN_ID_RAW"] = np.where(
      valid, le.classes_[np.clip(idx, 0, len(le.classes_) - 1)], "UNKNOWN"
  )
  summary = summary[["CAMPAIGN_ID_RAW", camp_col, "n", "n_pos"]]

print(summary.to_string(index=False))