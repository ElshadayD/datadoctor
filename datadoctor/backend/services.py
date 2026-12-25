import io, warnings
import numpy as np, pandas as pd
from scipy import stats

def num(v):
    return None if v is None or pd.isna(v) or np.isinf(v) else round(float(v), 4)

def load(name: str, raw: bytes) -> pd.DataFrame:
    ext = name.lower().rsplit(".", 1)[-1]
    if ext == "csv":
        try: df = pd.read_csv(io.BytesIO(raw), encoding="utf-8-sig")
        except UnicodeDecodeError: df = pd.read_csv(io.BytesIO(raw), encoding="latin-1")
    elif ext == "xlsx": df = pd.read_excel(io.BytesIO(raw))  # first sheet
    else: raise ValueError("Upload a .csv or .xlsx file.")
    seen, cols = set(), []
    for c in map(str, df.columns):
        n, i = c, 1
        while n in seen: n, i = f"{c}_{i}", i + 1
        seen.add(n); cols.append(n)
    df.columns = cols
    if not cols: raise ValueError("The file has no columns.")
    return df

def numeric(df):
    return df.select_dtypes(include=np.number).replace([np.inf, -np.inf], np.nan)

def outlier_mask(df):
    n = numeric(df)
    if n.empty: return n.notna()
    q1, q3 = n.quantile(.25), n.quantile(.75)
    iqr = q3 - q1
    return n.lt(q1 - 1.5 * iqr) | n.gt(q3 + 1.5 * iqr)

def inconsistent(df):
    out = {}
    for c in df.select_dtypes(include=["object", "category", "string"]):
        v = pd.Series(df[c].dropna().astype(str).unique())
        g = v.groupby(v.str.strip().str.replace(r"\s+", " ", regex=True).str.casefold()).apply(list)
        bad = [x for x in g if len(x) > 1]
        if bad: out[c] = bad[:5]
    return out

def constants(df):
    return [c for c in df if len(df) > 1 and df[c].nunique(dropna=False) <= 1]

def score(df):
    rows, cols = df.shape
    n, mask = numeric(df), outlier_mask(df)
    rules = [  # name, max points, observed ratio, ratio that loses all points
        ("Missingness", 30, df.isna().sum().sum() / max(df.size, 1), .30),
        ("Duplicate records", 20, df.duplicated().sum() / max(rows, 1), .20),
        ("Outliers", 15, mask.sum().sum() / max(n.count().sum(), 1), .10),
        ("Constant columns", 15, len(constants(df)) / max(cols, 1), .25),
        ("Consistency", 20, len(inconsistent(df)) / max(cols, 1), .25)]
    parts = [dict(name=a, max=m, ratio=num(r), lost=round(m * min(r / cap, 1), 1), cap=cap) for a, m, r, cap in rules]
    total = 0 if not rows or not cols else round(100 - sum(p["lost"] for p in parts))
    return dict(score=total, parts=parts)

def overview(df):
    return dict(rows=len(df), columns=df.shape[1], missing=int(df.isna().sum().sum()),
        duplicates=int(df.duplicated().sum()), outliers=int(outlier_mask(df).sum().sum()),
        constant=len(constants(df)), memory=int(df.memory_usage(deep=True).sum()),
        types=df.dtypes.astype(str).value_counts().to_dict(), **score(df))

def profile(df):
    n, out = numeric(df), []
    for c in df:
        s = df[c]
        p = dict(name=c, dtype=str(s.dtype), missing=int(s.isna().sum()),
                 missing_pct=num(s.isna().mean() * 100) or 0, unique=int(s.nunique()))
        if c in n:
            x = n[c].dropna()
            p.update(mean=num(x.mean()), median=num(x.median()), std=num(x.std()), min=num(x.min()), max=num(x.max()))
            if len(x):
                q = x.quantile([.25, .75]); iqr = q[.75] - q[.25]
                inside = x[(x >= q[.25] - 1.5 * iqr) & (x <= q[.75] + 1.5 * iqr)]
                p["box"] = [num(v) for v in (x.min(), inside.min(), q[.25], x.median(), q[.75], inside.max(), x.max())]
                h, e = np.histogram(x, bins=12)
                p["hist"] = [dict(label=f"{e[i]:.3g}", count=int(h[i])) for i in range(len(h))]
                if len(x) > 2 and x.nunique() > 1: p["skew"] = num(stats.skew(x))
        else:
            vc = s.dropna().astype(str).value_counts()
            p["top"] = vc.index[0] if len(vc) else None
            p["values"] = [dict(label=k[:30], count=int(v)) for k, v in vc.head(8).items()]
        out.append(p)
    return out

def correlations(df):
    n = numeric(df).iloc[:, :30]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore"); m = n.corr()
    return dict(columns=list(m.columns), matrix=[[num(v) for v in r] for r in m.values])

def findings(df):
    out, rows = [], max(len(df), 1)
    def add(sev, col, title, why): out.append(dict(severity=sev, column=col, title=title, explanation=why))
    level = lambda r: "high" if r > .2 else "medium" if r > .05 else "low"
    if not len(df): add("high", None, "Dataset is empty", "There are headers but no rows.")
    for c, k in df.isna().sum().items():
        if k: add(level(k / rows), c, f"{k} missing values", f"{k / rows:.1%} of rows have no value, which can bias results.")
    d = int(df.duplicated().sum())
    if d: add(level(d / rows), None, f"{d} duplicate rows", "Exact repeats give some records extra weight.")
    for c, k in outlier_mask(df).sum().items():
        if k: add(level(k / rows), c, f"{k} outliers", "Outside 1.5 × IQR from the quartiles. Check whether these are errors or real extremes.")
    for c in constants(df): add("medium", c, "Constant column", "It has one value, so it carries no information.")
    cm = correlations(df)
    for i, a in enumerate(cm["columns"]):
        for j in range(i + 1, len(cm["columns"])):
            r = cm["matrix"][i][j]
            if r is not None and abs(r) >= .9: add("medium", f"{a} / {cm['columns'][j]}", f"Highly correlated (r = {r:.2f})", "The columns may be redundant.")
    for c, g in inconsistent(df).items():
        add("medium", c, "Inconsistent categories", "Same value written differently: " + "; ".join(" | ".join(map(repr, x)) for x in g))
    return sorted(out, key=lambda f: ["high", "medium", "low"].index(f["severity"]))

def clean(df, o):
    d = df.drop(columns=[c for c in o.drop_columns if c in df]).copy()
    if not d.shape[1]: raise ValueError("Keep at least one column.")
    if o.remove_duplicates: d = d.drop_duplicates()
    for c in d:
        s = d[c]
        if not s.isna().any(): continue
        isnum = pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)
        method = o.numeric_method if isnum else o.categorical_method
        if method == "none": continue
        if method == "constant":
            v = o.numeric_constant if isnum else o.categorical_constant
            if not isnum: s = s.astype(object)
        elif s.dropna().empty: continue
        else: v = s.mode().iloc[0] if method == "mode" else getattr(s, method)()
        if isnum: s = s.astype(float)
        d[c] = s.fillna(v)
    if o.drop_missing_rows: d = d.dropna()
    if o.remove_outliers: d = d[~outlier_mask(d).any(axis=1)]
    return d
