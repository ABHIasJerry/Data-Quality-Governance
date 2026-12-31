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

-------------------------------

import joblib
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.model_selection import StratifiedKFold
from sklearn.calibration import calibration_curve


def _clip_probs(probs, eps=1e-6):
    p = np.asarray(probs, dtype=float).ravel()
    return np.clip(p, eps, 1.0 - eps)


def fit_calibrator(y_true, probs, method="sigmoid"):
    """Fit post-hoc probability calibrator on OOF or held-out calibration predictions."""
    y = np.asarray(y_true, dtype=int).ravel()
    p = _clip_probs(probs)

    if method == "isotonic":
        cal = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
        cal.fit(p, y)
        return cal

    if method == "sigmoid":
        logits = np.log(p / (1.0 - p)).reshape(-1, 1)
        cal = LogisticRegression(C=1.0, solver="lbfgs")
        cal.fit(logits, y)
        return cal

    raise ValueError(f"Unsupported calibration method: {method}")


def apply_calibrator(calibrator, probs, method="sigmoid"):
    """Apply a fitted calibrator to raw positive-class probabilities."""
    if calibrator is None:
        return np.asarray(probs, dtype=float).ravel()

    p = _clip_probs(probs)
    if method == "isotonic":
        return np.clip(calibrator.transform(p), 0.0, 1.0)

    if method == "sigmoid":
        logits = np.log(p / (1.0 - p)).reshape(-1, 1)
        return calibrator.predict_proba(logits)[:, 1]

    raise ValueError(f"Unsupported calibration method: {method}")


def compute_oof_calibrator(
    X_train,
    y_train,
    catftr,
    model_params,
    method="sigmoid",
    n_splits=5,
    random_state=42,
):
    """
    Generate leak-free OOF probabilities for the final CatBoost config and fit
    a calibrator on those OOF predictions.
    """
    from catboost import CatBoostClassifier, Pool

    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    oof_raw = np.zeros(len(y_train), dtype=float)
    y_arr = np.asarray(y_train, dtype=int)

    for fold, (tr_idx, va_idx) in enumerate(skf.split(X_train, y_arr), 1):
        X_tr, y_tr = X_train.iloc[tr_idx], y_arr[tr_idx]
        X_va, y_va = X_train.iloc[va_idx], y_arr[va_idx]

        params = dict(model_params)
        params["random_seed"] = random_state + fold

        m = CatBoostClassifier(**params)
        m.fit(
            Pool(X_tr, y_tr, cat_features=catftr),
            eval_set=Pool(X_va, y_va, cat_features=catftr),
            use_best_model=True,
        )
        oof_raw[va_idx] = m.predict_proba(Pool(X_va, cat_features=catftr))[:, 1]

    calibrator = fit_calibrator(y_arr, oof_raw, method=method)
    oof_cal = apply_calibrator(calibrator, oof_raw, method=method)

    print(f"OOF Raw  LogLoss: {log_loss(y_arr, oof_raw):.4f} | Brier: {brier_score_loss(y_arr, oof_raw):.4f}")
    print(f"OOF Cal  LogLoss: {log_loss(y_arr, oof_cal):.4f} | Brier: {brier_score_loss(y_arr, oof_cal):.4f}")
    return calibrator, oof_raw, oof_cal


def ece_score(y_true, probs, n_bins=10):
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(probs, dtype=float)
    df_c = pd.DataFrame({"y": y, "p": p})
    df_c["bin"] = pd.qcut(df_c["p"], q=n_bins, duplicates="drop")
    grp = df_c.groupby("bin", observed=False).agg(
        n=("y", "size"),-
        mean_pred=("p", "mean"),
        actual_rate=("y", "mean"),
    )
    return float(((grp["n"] / len(df_c)) * (grp["mean_pred"] - grp["actual_rate"]).abs()).sum())
    
--------------------------

# 1. Match the params from your final CatBoost model (Cell 52)
final_params = {
    "iterations": 1000,
    "learning_rate": 0.03,
    "verbose": False,
    "l2_leaf_reg": 5,
    "class_weights": [1, 1],
    "depth": 4,
    "cat_features": catftr,
    "loss_function": "Logloss",
    "eval_metric": "Logloss",
    "od_type": "Iter",
    "od_wait": 150,
    "train_dir": "/tmp/catboost_info",
}

# 2. Fit calibrator on OOF predictions of X_train (no test leakage)
cal_method = "sigmoid"  # switch to "isotonic" only if you have large, dense OOF bins
calibrator, oof_raw, oof_cal = compute_oof_calibrator(
    X_train, y_train, catftr, final_params, method=cal_method, n_splits=5
)

# 3. Score untouched X_test with raw vs calibrated probabilities
raw_test_proba = model.predict_proba(Pool(X_test, cat_features=catftr))[:, 1]
cal_test_proba = apply_calibrator(calibrator, raw_test_proba, method=cal_method)

print(f"Test ECE  raw={ece_score(y_test, raw_test_proba):.4f} -> cal={ece_score(y_test, cal_test_proba):.4f}")
print(f"Test Brier raw={brier_score_loss(y_test, raw_test_proba):.4f} -> cal={brier_score_loss(y_test, cal_test_proba):.4f}")

# 4. Save model + calibrator together (replaces bare joblib.dump(model, ...))
artifact = {
    "model": model,
    "calibrator": calibrator,
    "cal_method": cal_method,
    "features": list(X_test.columns),
    "cat_features": list(catftr),
    "threshold": float(thres),
}
joblib.dump(artifact, "model/hvac_catboost_model_v2.joblib")

------------------------------

from sklearn.metrics import brier_score_loss, log_loss
from sklearn.model_selection import train_test_split

# 1. Carve an early-stopping split from X_train ONLY (keep X_test untouched)
X_fit, X_es, y_fit, y_es = train_test_split(
    X_train, y_train, test_size=0.15, random_state=42, stratify=y_train
)

model = CatBoostClassifier(
    iterations=1200,
    learning_rate=0.03,
    verbose=False,
    random_seed=42,
    l2_leaf_reg=5,
    depth=4,
    cat_features=catftr,
    loss_function="Logloss",
    eval_metric="Logloss",
    od_type="Iter",
    od_wait=150,
    train_dir="/tmp/catboost_info",
)

model.fit(
    Pool(X_fit, y_fit, cat_features=catftr),
    eval_set=Pool(X_es, y_es, cat_features=catftr),
    use_best_model=True,
)

# 2. Unbiased evaluation on X_test (raw + calibrated)
raw_test_proba = model.predict_proba(Pool(X_test, cat_features=catftr))[:, 1]
cal_test_proba = apply_calibrator(
    cv_info["calibrator"], raw_test_proba, method=cv_info.get("cal_method", "sigmoid")
)

print(f"Raw  Test Logloss: {log_loss(y_test, raw_test_proba):.4f} | Brier: {brier_score_loss(y_test, raw_test_proba):.4f}")
print(f"Cal  Test Logloss: {log_loss(y_test, cal_test_proba):.4f} | Brier: {brier_score_loss(y_test, cal_test_proba):.4f}")

# 3. Check thresholded metrics strictly on X_test
test_pred_bin = (cal_test_proba >= cv_info["threshold"]).astype(int)
print(get_metrics(y_test, test_pred_bin, cal_test_proba))
----------------

cal_method = cv_info.get("cal_method", "sigmoid")
calibrator = cv_info.get("calibrator")

if calibrator is None:
  es_raw_proba = model.predict_proba(Pool(X_es, cat_features=catftr))[:, 1]
  calibrator = fit_calibrator(y_es, es_raw_proba, method=cal_method)
  cv_info["calibrator"] = calibrator
  cv_info["cal_method"] = cal_method

raw_test_proba = model.predict_proba(Pool(X_test, cat_features=catftr))[:, 1]
cal_test_proba = apply_calibrator(calibrator, raw_test_proba, method=cal_method)

print(
    f"Raw  Test Logloss: {log_loss(y_test, raw_test_proba):.4f} | Brier:"
    f" {brier_score_loss(y_test, raw_test_proba):.4f}"
)
print(
    f"Cal  Test Logloss: {log_loss(y_test, cal_test_proba):.4f} | Brier:"
    f" {brier_score_loss(y_test, cal_test_proba):.4f}"
)

---------------------------------

import joblib
import numpy as np
import pandas as pd
from catboost import Pool

# # model_loaded = joblib.load("model/hvac_catboost_model_v2.joblib")
model_loaded = model
df_new = pd.read_csv("HVAC_Finaldf.csv")

feature_cols = model_loaded.feature_names_
cat_idx = model_loaded.get_cat_feature_indices()
cat_cols = [feature_cols[i] for i in cat_idx]
X_new = df_new[feature_cols].copy()

for col in cat_cols:
  X_new[col] = X_new[col].where(X_new[col].notna(), "MISSING").astype(str)

pool_new = Pool(X_new, cat_features=cat_idx)
proba = model_loaded.predict_proba(pool_new)[:, 1]

print(
    "Tree Count:",
    getattr(model_loaded, "tree_count_", model_loaded.get_best_iteration()),
)
print("Unique probas:", pd.Series(proba).nunique())
print("Prob Summary:", np.quantile(proba, [0, 0.25, 0.5, 0.75, 0.9, 1.0]).round(4))

df_new["PROBABILITY_OF_CONVERSION"] = proba
threshold = thres  # Set CV tuned threshold
df_new["PREDICTED_CONVERSION"] = (
    df_new["PROBABILITY_OF_CONVERSION"] >= threshold
).astype(int)


def select_buckets_from_training(
    y_train_ref,
    train_probs_ref,
    mode="balanced",
    high_target_share=0.12,
    mid_floor_mult=1.15,
    high_floor_mult=2.25,
    cv_threshold=None,
    round_step=0.05,
):
  y = np.asarray(y_train_ref, dtype=int).ravel()
  p = np.asarray(train_probs_ref, dtype=float).ravel()
  mask = np.isfinite(p) & np.isin(y, [0, 1])
  y, p = y[mask], p[mask]

  base_rate = float(y.mean())
  raw_low_hi = np.clip(base_rate * mid_floor_mult, 0.10, 0.45)
  raw_mid_hi = np.clip(base_rate * high_floor_mult, raw_low_hi + 0.15, 0.85)

  if mode == "conservative":
    q_high = float(np.quantile(p, 1.0 - high_target_share))
    raw_mid_hi = float(
        np.clip(max(q_high, base_rate * 2.5), raw_low_hi + 0.15, 0.85)
    )
    raw_low_hi = float(
        np.clip(
            max(raw_low_hi, np.quantile(p, 0.50)), 0.10, raw_mid_hi - 0.15
        )
    )
  elif (
      mode == "balanced"
      and cv_threshold is not None
      and 0.15 <= cv_threshold <= 0.80
  ):
    raw_mid_hi = float(
        np.clip(
            0.7 * raw_mid_hi + 0.3 * cv_threshold, raw_low_hi + 0.15, 0.85
        )
    )

  def snap(val):
    return float(np.clip(np.round(val / round_step) * round_step, 0.05, 0.95))

  low_hi = snap(raw_low_hi)
  mid_hi = snap(raw_mid_hi)
  if mid_hi <= low_hi + round_step:
    mid_hi = float(np.clip(low_hi + 2 * round_step, 0.10, 0.95))

  return [
      ("Low", 0.00, low_hi),
      ("Medium", low_hi, mid_hi),
      ("High", mid_hi, 1.00),
  ]


# Resolve reference training labels & probabilities (OOF calibrated preferred, fallback to raw/eval)
if "oof_cal" in globals() and len(oof_cal) == len(y_train):
  ref_probs = oof_cal
elif "y_train_pred_proba" in globals() and len(y_train_pred_proba) == len(
    y_train
):
  ref_probs = y_train_pred_proba
else:
  ref_probs = model_loaded.predict_proba(
      Pool(X_train, cat_features=catftr)
  )[:, 1]

BUCKET_MODE = "balanced"  # or "conservative"
if BUCKET_MODE == "conservative":
  BUCKETS = select_buckets_from_training(
      y_train, ref_probs, mode="conservative", high_target_share=0.12
  )
else:
  BUCKETS = select_buckets_from_training(
      y_train, ref_probs, mode="balanced", cv_threshold=threshold
  )

low_label, _, low_hi = BUCKETS[0]
mid_label, _, mid_hi = BUCKETS[1]
high_label, _, _ = BUCKETS[2]

df_new["LEAD_BUCKET"] = np.select(
    [
        df_new["PROBABILITY_OF_CONVERSION"] <= low_hi,
        df_new["PROBABILITY_OF_CONVERSION"] <= mid_hi,
        df_new["PROBABILITY_OF_CONVERSION"] > mid_hi,
    ],
    [
        low_label,
        mid_label,
        high_label,
    ],
    default="Unknown",
)

print("Selected BUCKETS:", BUCKETS)

# Display predictions
display(
    df_new[
        ["PROBABILITY_OF_CONVERSION", "PREDICTED_CONVERSION", "LEAD_BUCKET"]
    ].head(20)
)

# df_new.to_csv("HVAC_NEW_PREDICTIONS.csv", index=False)
print("Predictions generated successfully!")
print("Total records:", len(df_new))
print("Predicted conversions:", df_new["PREDICTED_CONVERSION"].sum())
print(
    "Average conversion probability:",
    round(df_new["PROBABILITY_OF_CONVERSION"].mean(), 4),
)
print("\nLead Bucket Distribution:")
print(df_new["LEAD_BUCKET"].value_counts())

------------------------

import joblib
import numpy as np
import pandas as pd
from catboost import Pool

model_loaded = model
df_new = pd.read_csv("HVAC_Finaldf.csv")

feature_cols = model_loaded.feature_names_
cat_idx = model_loaded.get_cat_feature_indices()
cat_cols = [feature_cols[i] for i in cat_idx]
X_new = df_new[feature_cols].copy()

for col in cat_cols:
  X_new[col] = X_new[col].where(X_new[col].notna(), "MISSING").astype(str)

proba = model_loaded.predict_proba(Pool(X_new, cat_features=cat_idx))[:, 1]

df_new["PROBABILITY_OF_CONVERSION"] = proba
threshold = thres
df_new["PREDICTED_CONVERSION"] = (
    df_new["PROBABILITY_OF_CONVERSION"] >= threshold
).astype(int)

# Simple bucket cutoffs derived from training base win rate (~21-22%)
base_rate = float(np.mean(y_train))
low_hi = round(np.clip(base_rate * 1.15, 0.15, 0.35), 2)
mid_hi = round(np.clip(base_rate * 2.50, low_hi + 0.15, 0.75), 2)

BUCKETS = [
    ("Low", 0.00, low_hi),
    ("Medium", low_hi, mid_hi),
    ("High", mid_hi, 1.00),
]

df_new["LEAD_BUCKET"] = np.select(
    [
        df_new["PROBABILITY_OF_CONVERSION"] <= low_hi,
        df_new["PROBABILITY_OF_CONVERSION"] <= mid_hi,
        df_new["PROBABILITY_OF_CONVERSION"] > mid_hi,
    ],
    ["Low", "Medium", "High"],
    default="Unknown",
)

print("BUCKETS:", BUCKETS)
display(
    df_new[
        ["PROBABILITY_OF_CONVERSION", "PREDICTED_CONVERSION", "LEAD_BUCKET"]
    ].head(20)
)
print("Total records:", len(df_new))
print("Predicted conversions:", df_new["PREDICTED_CONVERSION"].sum())
print(
    "Average conversion probability:",
    round(df_new["PROBABILITY_OF_CONVERSION"].mean(), 4),
)
print("\nLead Bucket Distribution:")
print(df_new["LEAD_BUCKET"].value_counts())

----------------------------

import numpy as np
import pandas as pd

# 1. Resolve OPP_ISWON and OPP_ISCLOSED directly (with case-insensitive fallback)
df_eval = df_new.copy()
col_map = {c.lower().strip(): c for c in df_eval.columns}
won_col = "OPP_ISWON" if "OPP_ISWON" in df_eval.columns else col_map.get("opp_iswon")
closed_col = (
    "OPP_ISCLOSED" if "OPP_ISCLOSED" in df_eval.columns else col_map.get("opp_isclosed")
)

if not won_col or not closed_col or won_col not in df_eval.columns or closed_col not in df_eval.columns:
    matching = [c for c in df_eval.columns if any(k in c.lower() for k in ("opp", "won", "closed"))]
    raise KeyError(f"Missing OPP_ISWON/OPP_ISCLOSED. Matching cols: {matching}")


def to_bool_mask(series):
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False)
    num = pd.to_numeric(series, errors="coerce")
    txt = series.astype(str).str.strip().str.lower()
    return (num == 1) | txt.isin({"true", "t", "yes", "y"})


# Deal is won and successfully closed only when BOTH are true
df_eval["ACTUAL_WON_CLOSED"] = (
    to_bool_mask(df_eval[won_col]) & to_bool_mask(df_eval[closed_col])
).astype(int)

# 2. Bucket-level summary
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
# Positive = model over-predicts relative to actual win rate
bucket_summary["Overprediction_Gap_pp"] = (
    bucket_summary["Mean_Predicted_Prob_%"] - bucket_summary["Actual_Conversion_Rate_%"]
)

display_cols = [
    "Total_Leads",
    "Predicted_Conversions",
    "Actual_Won_Closed",
    "Share_of_Actual_Wins_%",
    "Mean_Predicted_Prob_%",
    "Actual_Conversion_Rate_%",
    "Overprediction_Gap_pp",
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
    high_pred_share = (high_df["PREDICTED_CONVERSION"] == 1).mean() * 100
    print(
        f"\nHigh bucket summary: {high_convincing_wins}/{high_total_wins} actual won+closed "
        f"were also predicted=1 (out of {len(high_df)} High leads; {high_pred_share:.1f}% pred=1); "
        f"actual={high_actual_rate:.2f}% vs mean pred={high_pred_prob:.2f}%"
    )