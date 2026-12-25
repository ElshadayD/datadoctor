"""DataDoctor: Automated Dataset Health Checker. Run: streamlit run app.py"""
import csv
import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import streamlit as st

st.set_page_config(page_title="DataDoctor", page_icon="🩺", layout="wide")
TEAL, CORAL = "#0F766E", "#E4572E"
sns.set_theme(style="whitegrid")
plt.rcParams["text.parse_math"] = False  # column names may contain "$"

st.markdown(f"""<style>
[data-testid="stMetric"] {{border:1px solid rgba(15,118,110,.35); border-left:5px solid {TEAL};
  border-radius:10px; padding:14px 16px;}}
.hero {{background:{TEAL}; color:white; border-radius:14px; padding:20px 28px; margin-bottom:18px;}}
.hero h1 {{color:white; margin:0; padding:0;}} .hero p {{margin:4px 0 0;}}
</style>""", unsafe_allow_html=True)


# ---------- Loading ----------
def unique_names(cols):
    seen, out = set(), []
    for c in map(str, cols):
        name, i = c, 1
        while name in seen:
            name, i = f"{c}_{i}", i + 1
        seen.add(name)
        out.append(name)
    return out


@st.cache_data(show_spinner="Reading file...")
def load(data: bytes, filename: str, sheet=None) -> pd.DataFrame:
    if filename.lower().endswith(".csv"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        try:
            sep = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|").delimiter
        except csv.Error:
            sep = ","
        df = pd.read_csv(io.StringIO(text), sep=sep, low_memory=False)
    else:
        df = pd.read_excel(io.BytesIO(data), sheet_name=sheet)
    df.columns = unique_names(df.columns)
    return df


def normalize(df):
    """Analysis copy: blank text and infinity count as missing."""
    return df.replace(r"^\s*$", np.nan, regex=True).replace([np.inf, -np.inf], np.nan).infer_objects()


def numeric_cols(df):
    return list(df.select_dtypes(include="number", exclude="timedelta").columns)


# ---------- Analysis ----------
@st.cache_data(show_spinner="Running health checks...")
def analyze(df: pd.DataFrame, threshold: float):
    rows, n_cols = df.shape
    nums = numeric_cols(df)
    info = pd.DataFrame({
        "column": df.columns,
        "type": df.dtypes.astype(str).values,
        "missing": df.isna().sum().values,
        "missing_pct": (df.isna().sum() / max(rows, 1) * 100).round(2).values,
        "unique": df.nunique().values,
    })
    info["empty"] = info["missing"] == rows
    info["constant"] = (info["unique"] == 1) & ~info["empty"]

    outliers, masks = [], {}
    for col in nums:
        s = df[col].dropna().astype(float)
        if len(s) < 4:
            continue
        q1, q3 = np.percentile(s, [25, 75])
        lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
        mask = (s < lo) | (s > hi)
        masks[col] = mask[mask].index
        outliers.append((col, q1, q3, lo, hi, int(mask.sum()), round(mask.mean() * 100, 2)))
    outliers = pd.DataFrame(outliers, columns=["column", "q1", "q3", "lower", "upper", "outliers", "outlier_pct"])

    usable = [c for c in nums if df[c].nunique() > 1]
    corr = df[usable].astype(float).corr(min_periods=3)
    pairs = [(a, b, round(corr.loc[a, b], 4))
             for i, a in enumerate(usable) for b in usable[i + 1:]
             if abs(corr.loc[a, b]) >= threshold]
    pairs = pd.DataFrame(pairs, columns=["column_a", "column_b", "correlation"])
    dup_mask = df.duplicated()

    # Transparent score: each penalty = min(cap, rate x weight)
    numeric_values = int(df[nums].count().sum())
    rules = [
        ("Missing cells", df.isna().sum().sum() / max(df.size, 1) * 100, 1.0, 40),
        ("Duplicate rows", dup_mask.sum() / max(rows, 1) * 100, 1.0, 20),
        ("Outlier values", outliers["outliers"].sum() / max(numeric_values, 1) * 100, 1.0, 15),
        ("Empty or constant columns", (info["empty"] | info["constant"]).sum() / max(n_cols, 1) * 100, 0.5, 15),
        ("Redundant correlated columns", pairs["column_b"].nunique() / max(n_cols, 1) * 100, 0.25, 10),
    ]
    breakdown = pd.DataFrame(
        [(name, round(rate, 2), weight, cap, round(min(cap, rate * weight), 2))
         for name, rate, weight, cap in rules],
        columns=["rule", "rate_pct", "points_per_pct", "max_penalty", "penalty"])
    score = max(0, round(100 - breakdown["penalty"].sum())) if rows else 0
    return info, outliers, masks, corr, pairs, dup_mask, breakdown, score


def build_report(df, info, outliers, pairs, dup_mask, breakdown, score):
    records = [("dataset", "all", k, v) for k, v in {
        "rows": len(df), "columns": df.shape[1], "duplicate_rows": int(dup_mask.sum()),
        "memory_mb": round(df.memory_usage(deep=True).sum() / 1024**2, 3), "quality_score": score}.items()]
    for section, table, key in [("column", info, "column"), ("outliers", outliers, "column"),
                                ("score_rule", breakdown, "rule")]:
        for row in table.to_dict("records"):
            records += [(section, row[key], k, v) for k, v in row.items() if k != key]
    records += [("correlation", f"{r.column_a} | {r.column_b}", "pearson_r", r.correlation)
                for r in pairs.itertuples()]
    out = pd.DataFrame(records, columns=["section", "item", "metric", "value"])
    return out.to_csv(index=False).encode("utf-8-sig")


def clean(df, blanks, dedupe, drop_empty, num_how, text_how):
    out = normalize(df) if blanks else df.copy()
    if drop_empty:
        out = out.dropna(axis=1, how="all")
    if dedupe:
        out = out.drop_duplicates()
    nums = numeric_cols(out)
    for col in out.columns:
        how = num_how if col in nums else text_how
        if how == "Leave as is" or not out[col].isna().any() or out[col].isna().all():
            continue
        if how == "Drop rows":
            out = out[out[col].notna()]
        elif how in ("Median", "Mean"):
            values = out[col].astype(float)
            out = out.assign(**{col: values.fillna(getattr(values, how.lower())())})
        elif how == "Zero":
            out = out.assign(**{col: out[col].fillna(0)})
        elif how == "Most frequent":
            out = out.assign(**{col: out[col].fillna(out[col].mode().iloc[0])})
        elif not pd.api.types.is_datetime64_any_dtype(out[col]):  # "Unknown"
            out = out.assign(**{col: out[col].astype(object).fillna("Unknown")})
    return out.drop_duplicates() if dedupe else out


def show(fig):
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)


# ---------- Interface ----------
st.sidebar.title("🩺 DataDoctor")
upload = st.sidebar.file_uploader("Upload a dataset", type=["csv", "xlsx", "xls"])
st.markdown('<div class="hero"><h1>DataDoctor</h1><p>Automated dataset health checker. '
            'Your data stays on the machine running this app.</p></div>', unsafe_allow_html=True)
if upload is None:
    st.info("Upload a CSV or Excel file in the sidebar to start the check-up.")
    st.stop()

try:
    data, sheet = upload.getvalue(), None
    if not upload.name.lower().endswith(".csv"):
        with pd.ExcelFile(io.BytesIO(data)) as book:
            sheet = st.sidebar.selectbox("Worksheet", book.sheet_names)
    raw = load(data, upload.name, sheet)
except Exception as err:
    st.error(f"Could not read this file. Check that it is a valid CSV or Excel file. Details: {err}")
    st.stop()
if raw.shape[1] == 0:
    st.error("This file or worksheet has no columns.")
    st.stop()

page = st.sidebar.radio("Go to", ["Overview", "Quality checks", "Visualizations",
                                  "Data preview", "Clean and export"])
threshold = st.sidebar.slider("High-correlation threshold (|r|)", 0.70, 1.00, 0.90, 0.01)
df = normalize(raw)
info, outliers, masks, corr, pairs, dup_mask, breakdown, score = analyze(df, threshold)
if df.empty:
    st.warning("The dataset has headers but no rows, so its score is 0.")

if page == "Overview":
    verdict = "Healthy" if score >= 85 else "Needs attention" if score >= 60 else "Poor"
    c = st.columns(5)
    c[0].metric("Quality score", f"{score}/100", verdict, delta_color="off")
    c[1].metric("Rows", f"{len(df):,}")
    c[2].metric("Columns", df.shape[1])
    c[3].metric("Memory", f"{raw.memory_usage(deep=True).sum() / 1024**2:.2f} MB")
    c[4].metric("Duplicate rows", f"{int(dup_mask.sum()):,}")
    st.progress(score / 100)
    st.subheader("How the score is calculated")
    st.caption("Score = 100 minus the penalties below. Each penalty is rate × points per percent, "
               "up to its maximum. Blank text and infinite values count as missing. "
               "An empty column counts under both missing cells and empty columns.")
    st.dataframe(breakdown, hide_index=True)
    st.subheader("Column types")
    st.dataframe(info[["column", "type", "unique", "missing_pct"]], hide_index=True)
    st.download_button("Download quality report (CSV)",
                       build_report(df, info, outliers, pairs, dup_mask, breakdown, score),
                       "datadoctor_report.csv", "text/csv")

elif page == "Quality checks":
    tabs = st.tabs(["Missing values", "Duplicates", "Outliers", "Constant and correlated"])
    with tabs[0]:
        st.dataframe(info[["column", "missing", "missing_pct", "empty"]]
                     .sort_values("missing_pct", ascending=False), hide_index=True)
    with tabs[1]:
        st.metric("Repeated rows (beyond first occurrence)", int(dup_mask.sum()))
        if dup_mask.any():
            st.dataframe(df[df.duplicated(keep=False)].head(1000))
    with tabs[2]:
        st.caption("IQR rule: below Q1 − 1.5×IQR or above Q3 + 1.5×IQR. Flagged values may be genuine. "
                   "Columns with fewer than 4 values are skipped.")
        st.dataframe(outliers, hide_index=True)
        if masks:
            col = st.selectbox("Show outlier rows for", list(masks))
            st.dataframe(df.loc[masks[col]].head(1000))
    with tabs[3]:
        flat = info[info["empty"] | info["constant"]]
        st.write("Empty or constant columns")
        st.dataframe(flat[["column", "empty", "constant"]], hide_index=True)
        st.write(f"Numeric pairs with |r| ≥ {threshold:.2f}")
        st.dataframe(pairs, hide_index=True)

elif page == "Visualizations":
    tabs = st.tabs(["Missing values", "Distributions", "Outliers", "Correlations"])
    nums = [c for c in numeric_cols(df) if df[c].notna().any()]
    with tabs[0]:
        miss = info[info["missing"] > 0].nlargest(30, "missing_pct")
        if miss.empty:
            st.success("No missing values found.")
        else:
            fig, ax = plt.subplots(figsize=(10, max(2.5, len(miss) * .35)))
            sns.barplot(data=miss, x="missing_pct", y="column", color=CORAL, ax=ax)
            ax.set(xlabel="Missing (%)", ylabel="", xlim=(0, 100))
            show(fig)
    with tabs[1]:
        if nums:
            col = st.selectbox("Numeric column", nums)
            bins = st.slider("Bins", 5, 100, 30)
            fig, (top, bottom) = plt.subplots(2, 1, figsize=(10, 5), sharex=True,
                                              gridspec_kw={"height_ratios": [3, 1]})
            values = df[col].dropna().astype(float)
            sns.histplot(x=values, bins=bins, color=TEAL, ax=top)
            sns.boxplot(x=values, color=CORAL, ax=bottom)
            bottom.set_xlabel(col)
            show(fig)
        else:
            st.info("There are no numeric columns to plot.")
    with tabs[2]:
        flagged = outliers[outliers["outliers"] > 0].nlargest(30, "outliers")
        if flagged.empty:
            st.success("No IQR outliers found.")
        else:
            fig, ax = plt.subplots(figsize=(10, max(2.5, len(flagged) * .35)))
            sns.barplot(data=flagged, x="outliers", y="column", color=CORAL, ax=ax)
            ax.set(xlabel="Outlier count", ylabel="")
            show(fig)
    with tabs[3]:
        chosen = st.multiselect("Columns", list(corr.columns), list(corr.columns)[:15])
        if len(chosen) >= 2:
            size = max(6, len(chosen) * .6)
            fig, ax = plt.subplots(figsize=(size + 2, size))
            sns.heatmap(corr.loc[chosen, chosen], vmin=-1, vmax=1, center=0, cmap="vlag",
                        annot=len(chosen) <= 15, fmt=".2f", ax=ax)
            show(fig)
        else:
            st.info("Select at least two non-constant numeric columns.")

elif page == "Data preview":
    st.caption("Original data, exactly as loaded.")
    cols = st.multiselect("Columns", list(raw.columns), list(raw.columns))
    query = st.text_input("Search rows")
    view = raw[cols]
    if query and cols:
        hits = view.astype(str).apply(lambda s: s.str.contains(query, case=False, regex=False))
        view = view[hits.any(axis=1)]
    limit = st.selectbox("Rows to show", [25, 100, 500, 1000])
    st.write(f"{len(view):,} matching rows")
    st.dataframe(view.head(limit))

else:
    st.info("Cleaning works on a copy. Your uploaded file is never changed.")
    blanks = st.checkbox("Treat blank text and infinity as missing", True)
    dedupe = st.checkbox("Remove duplicate rows")
    drop_empty = st.checkbox("Drop completely empty columns")
    a, b = st.columns(2)
    num_how = a.selectbox("Missing numbers", ["Leave as is", "Median", "Mean", "Zero", "Drop rows"])
    text_how = b.selectbox("Missing text, dates and other values",
                           ["Leave as is", "Most frequent", "Unknown", "Drop rows"])
    result = clean(raw, blanks, dedupe, drop_empty, num_how, text_how)
    c = st.columns(3)
    c[0].metric("Rows", f"{len(result):,}", f"{len(result) - len(raw):,}", delta_color="off")
    c[1].metric("Columns", result.shape[1], result.shape[1] - raw.shape[1], delta_color="off")
    c[2].metric("Missing cells", f"{int(result.isna().sum().sum()):,}")
    st.dataframe(result.head(100))
    st.download_button("Download cleaned dataset (CSV)",
                       result.to_csv(index=False).encode("utf-8-sig"),
                       "cleaned_dataset.csv", "text/csv")
