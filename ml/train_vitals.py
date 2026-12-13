"""Train the vital-sign urgency model on real emergency-department visits (CDC NHAMCS).

    python ml/train_vitals.py            # downloads about 56 MB into ml/data/nhamcs/ on first run
    python ml/train_vitals.py --data DIR # use files already downloaded

Data: National Hospital Ambulatory Medical Care Survey, emergency department public-use files, 2007-2022,
published by the US National Center for Health Statistics. Use is for statistical analysis only; make no
attempt to identify anyone. The raw files are not stored in this repository.

Target: triage level IMMEDR 1-2 (urgent) against 3-5. Visits without a level are dropped.
Split by time, so the test years are never seen: train to 2019, choose the threshold on 2020, test 2021-22.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from medos import triage  # noqa: E402
from medos.vitals_model import FIELDS, MODEL_PATH, clean, features  # noqa: E402

BASE = "https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Dataset_Documentation/NHAMCS/stata/"
FILES = ["ed2007-stata.exe", "ED2008-stata.exe", "ED2009-stata.exe", "ed2010-stata.exe",
         "ed2011-stata.zip", "ed2012-stata.zip", "ed2013-stata.zip", "ed2014-stata.zip",
         "ED2015-stata.zip", "ED2016-stata.zip", "ed2017-stata.zip", "ED2018-stata.zip",
         "ED2019-stata.zip", "ed2020-stata.zip", "ed2021-stata.zip", "ed2022-stata.zip"]
COLUMNS = {"age": "AGE", "temp": "TEMPF", "pulse": "PULSE", "spo2": "POPCT", "bp_sys": "BPSYS",
           "pain": "PAINSCALE"}
REPORT = ROOT / "ml" / "reports" / "vitals_metrics.md"
FLAG_SHARE = 0.20   # flag about one visit in five for a second look


def read_year(path: Path) -> pd.DataFrame:
    """The .exe files are self-extracting zips: they are read as zips and never run."""
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".dta"))
        df = pd.read_stata(io.BytesIO(z.read(name)), convert_categoricals=False)
    df.columns = [c.upper() for c in df.columns]
    year = int("".join(ch for ch in path.name.split("-")[0] if ch.isdigit()))
    out = pd.DataFrame({k: df[c] if c in df else np.nan for k, c in COLUMNS.items()})
    out["temp"] = out["temp"] / 10.0 if out["temp"].max() > 200 else out["temp"]   # stored in tenths
    out["level"] = df["IMMEDR"] if "IMMEDR" in df else np.nan
    out["year"] = year
    return out


def load_data(folder: Path) -> tuple[pd.DataFrame, int]:
    folder.mkdir(parents=True, exist_ok=True)
    frames = []
    for name in FILES:
        path = folder / name
        if not path.exists():
            print("downloading", name)
            urllib.request.urlretrieve(BASE + name, path)
        frames.append(read_year(path))
    data = pd.concat(frames, ignore_index=True)
    return data[data["level"].isin([1, 2, 3, 4, 5])].reset_index(drop=True), len(data)


def matrix(df: pd.DataFrame) -> np.ndarray:
    return np.array([features(row) for row in df[list(FIELDS)].to_dict("records")])


def rules_urgent(df: pd.DataFrame) -> np.ndarray:
    """What MedOS's own rules say from the same numbers: critical or high counts as urgent."""
    out = []
    for row in df[list(FIELDS)].to_dict("records"):
        v = {k: clean(k, row[k]) for k in FIELDS}
        level = triage.analyse("", v["age"], None, {k: x for k, x in v.items() if k != "age" and x is not None})["level"]
        out.append(level in ("critical", "high"))
    return np.array(out)


def at(y: np.ndarray, flagged: np.ndarray) -> tuple[float, float, float]:
    hit = int((flagged & y).sum())
    return flagged.mean(), hit / max(int(y.sum()), 1), hit / max(int(flagged.sum()), 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=ROOT / "ml" / "data" / "nhamcs")
    data, total = load_data(ap.parse_args().data)
    data["y"] = data["level"].isin([1, 2])
    train, val, test = data[data.year <= 2019], data[data.year == 2020], data[data.year >= 2021]
    Xtr, Xva, Xte = matrix(train), matrix(val), matrix(test)
    lr = LogisticRegression(C=1.0, max_iter=5000).fit(Xtr, train.y)
    threshold = float(np.quantile(lr.predict_proba(Xva)[:, 1], 1 - FLAG_SHARE))
    p = lr.predict_proba(Xte)[:, 1]
    boost = HistGradientBoostingClassifier(random_state=7).fit(train[list(FIELDS)], train.y)
    p_boost = boost.predict_proba(test[list(FIELDS)])[:, 1]
    y = test.y.to_numpy()

    model = {"name": "vitals-urgency", "intercept": float(lr.intercept_[0]),
             "weights": [float(w) for w in lr.coef_[0]], "threshold": threshold,
             "trained_on": len(train)}
    MODEL_PATH.write_text(json.dumps(model, indent=1), encoding="utf-8")

    rows = [("MedOS vital-sign rules", at(y, rules_urgent(test)), None, None),
            ("Logistic regression (used)", at(y, p >= threshold), roc_auc_score(y, p), average_precision_score(y, p)),
            ("Gradient boosting (not used)", at(y, p_boost >= np.quantile(p_boost, 1 - (p >= threshold).mean())),
             roc_auc_score(y, p_boost), average_precision_score(y, p_boost))]
    lines = [
        "# Vital-sign urgency model: results on real visits", "",
        "Source: CDC NHAMCS emergency department public-use files, 2007-2022 (United States).",
        f"{total:,} visits, of which {len(data):,} have a recorded triage level (2009-2022).",
        f"Train 2009-2019: {len(train):,}. Threshold chosen on 2020: {len(val):,}. "
        f"Test 2021-2022: {len(test):,}, of which {y.mean():.1%} were urgent.", "",
        "| Method | Visits flagged | Urgent visits caught | Flags that were urgent | AUROC | Average precision |",
        "|---|---|---|---|---|---|"]
    for name, (share, recall, precision), auc, ap_ in rows:
        score = f"{auc:.3f} | {ap_:.3f}" if auc is not None else "n/a | n/a"
        lines.append(f"| {name} | {share:.1%} | {recall:.1%} | {precision:.1%} | {score} |")
    lines += ["", "## Limits", "",
              "- Age and vital signs alone are weak evidence for urgency: the complaint matters most.",
              "- United States data from a national sample; it has not been validated for Indian hospitals.",
              "- The labels are nurses' triage ratings, not patient outcomes. Survey weights are not applied.",
              "- It is advisory only and is not clinical validation."]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(REPORT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
