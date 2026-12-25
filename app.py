"""DataDoctor: a guided dataset health check. Run: python app.py"""
import csv, io, sys
from html import escape

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.express as px
import seaborn as sns
import streamlit as st

THEME = {"theme.base": "light", "theme.primaryColor": "#1D4ED8", "theme.backgroundColor": "#F8FAFC",
         "theme.secondaryBackgroundColor": "#FFFFFF", "theme.textColor": "#111827"}
if __name__ == "__main__" and not st.runtime.exists():
    from streamlit.web import cli
    sys.argv = ["streamlit", "run", __file__, "--server.address=localhost",
                "--client.toolbarMode=minimal", "--browser.gatherUsageStats=false"]
    sys.argv += [f"--{k}={v}" for k, v in THEME.items()]
    sys.exit(cli.main())

st.set_page_config(page_title="DataDoctor", page_icon="🩺", layout="centered")
if st.get_option("theme.base") != "light":  # also covers "streamlit run app.py"
    for key, value in THEME.items():
        st._config.set_option(key, value)
    st.rerun()

st.markdown("""<style>
#MainMenu, footer, .stDeployButton, [data-testid="stDecoration"] {display:none}
[data-testid="stHeader"] {background:transparent}
.block-container {max-width:860px; padding-top:2rem}
button[kind="primary"], button[kind="primary"] * {color:#FFFFFF !important}
.box {background:#FFFFFF; color:#111827; border:1px solid #D1D5DB; border-left:8px solid;
      border-radius:12px; padding:14px 18px; margin:8px 0}
.big {font-size:44px; font-weight:800}
</style>""", unsafe_allow_html=True)


def load(name, data, sheet=None):
    if name.lower().endswith(".csv"):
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
    names = []
    for c in map(str, df.columns):
        n, i = c, 1
        while n in names:
            n, i = f"{c}_{i}", i + 1
        names.append(n)
    df.columns = names
    return df


def normalize(df):
    out = df.copy()
    for c in out.select_dtypes(exclude=["number", "bool", "datetime"]):
        out[c] = out[c].mask(out[c].astype(str).str.strip() == "")
    return out.replace([np.inf, -np.inf], np.nan).infer_objects()


def numeric(df):
    return list(df.select_dtypes(include="number", exclude="timedelta").columns)


def text_cols(df):
    return [c for c in df.select_dtypes(exclude=["number", "bool", "datetime", "timedelta"])]


def as_number(s):
    """Return numbers if at least 90% of a text column parses, else None."""
    t = s.dropna().astype(str).str.strip()
    if t.empty or t.str.match(r"^0\d").any():  # leading zeros are usually codes
        return None
    parsed = pd.to_numeric(t.str.replace(r"(?<=\d),(?=\d{3}\b)", "", regex=True), errors="coerce")
    return parsed if parsed.notna().mean() >= 0.9 else None


@st.cache_data(show_spinner="Examining your data...")
def analyze(df, threshold):
    rows, ncol = df.shape
    nums = numeric(df)
    info = pd.DataFrame({"column": df.columns, "type": [str(t) for t in df.dtypes],
                         "missing": df.isna().sum().values, "unique": df.nunique().values,
                         "memory_kb": (df.memory_usage(deep=True, index=False) / 1024).round(1).values})
    info["missing_pct"] = (info["missing"] / max(rows, 1) * 100).round(2)
    empty = info["missing"] == rows
    constant = (info["unique"] == 1) & ~empty
    findings = []  # (severity, title, advice)

    def add(level, title, advice):
        findings.append((level, title, advice))

    for r in info.itertuples():
        if empty[r.Index]:
            add("High", f"{r.column} is empty", "Drop it, or check the export that produced it.")
        elif r.missing:
            add("High" if r.missing_pct >= 30 else "Medium", f"{r.column}: {r.missing_pct}% missing",
                "Some cells are blank. Find out why, then fill them in or remove those rows in step 4.")
        if constant[r.Index]:
            add("Medium", f"{r.column} has one value", "Every row is the same, so this column tells you nothing.")
        if rows > 20 and r.unique == rows and r.column not in nums:
            add("Info", f"{r.column} looks like an identifier", "Every row is different, like an ID number. Keep it for reference only.")

    bad_format = set()
    for c in text_cols(df):
        s = df[c].dropna().astype(str)
        if s.empty:
            continue
        if as_number(s) is not None:
            bad_format.add(c)
            add("Medium", f"{c}: numbers stored as text", "Tick Turn text into numbers in step 4.")
        elif s.str.match(r"^\s*\d{1,4}[-/]\d{1,2}[-/]\d{1,4}").mean() >= 0.9:
            add("Info", f"{c}: dates stored as text", "Check the day and month order before using these dates.")
        if (s != s.str.strip()).any():
            bad_format.add(c)
            add("Low", f"{c}: stray spaces", "Remove them in step 4.")
        if s.str.strip().str.lower().nunique() < s.str.strip().nunique():
            bad_format.add(c)
            add("Medium", f"{c}: inconsistent capitalisation", "The same word is written in different ways. Make the spelling match.")
        share = s.value_counts(normalize=True)
        if 1 < len(share) <= 20 and share.iloc[0] >= 0.9:
            add("Low", f"{c}: heavily imbalanced", "One category covers at least 90% of values.")

    stats, masks = [], {}
    for c in nums:
        s = df[c].dropna().astype(float)
        if s.empty:
            continue
        q1, med, q3 = s.quantile([.25, .5, .75])
        lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
        mask = (s < lo) | (s > hi) if len(s) >= 4 else s != s
        mad = (s - med).abs().median()
        robust = int((0.6745 * (s - med).abs() / mad > 3.5).sum()) if mad > 0 else 0
        masks[c] = mask[mask].index
        stats.append({"column": c, "mean": s.mean(), "median": med, "std": s.std(), "min": s.min(),
                      "max": s.max(), "skew": s.skew(), "kurtosis": s.kurt(), "lower": lo, "upper": hi,
                      "iqr_outliers": int(mask.sum()), "robust_z_outliers": robust})
        if mask.any():
            add("Low", f"{c}: {int(mask.sum())} unusual values", "Far higher or lower than the rest. Check they are correct.")
        if abs(s.skew()) > 2:
            add("Info", f"{c} is very uneven", "A few values are much larger or smaller than most.")
    stats = pd.DataFrame(stats, columns=["column", "mean", "median", "std", "min", "max", "skew",
                                         "kurtosis", "lower", "upper", "iqr_outliers",
                                         "robust_z_outliers"])

    usable = [c for c in nums if df[c].nunique() > 1]
    pearson = df[usable].astype(float).corr(min_periods=3)
    pairs = [(a, b, pearson.loc[a, b]) for i, a in enumerate(usable) for b in usable[i + 1:]
             if abs(pearson.loc[a, b]) >= threshold]
    for a, b, r in pairs:
        add("Medium", f"{a} and {b} move almost together", "They may repeat the same information.")
    dups = int(df.duplicated().sum())
    if dups:
        add("High", f"{dups} duplicate rows", "These rows appear more than once. Remove them in step 4 if that is a mistake.")

    multi = []
    X = df[usable].dropna().astype(float)
    k = len(usable)
    if k >= 2 and len(X) > 5 * k:
        d = (X - X.mean()).to_numpy()
        dist = np.einsum("ij,jk,ik->i", d, np.linalg.pinv(np.cov(d, rowvar=False)), d)
        cut = k * (1 - 2 / (9 * k) + 2.326 * np.sqrt(2 / (9 * k))) ** 3  # ~99% chi-square
        multi = list(X.index[dist > cut])

    values = max(int(df[nums].count().sum()), 1)
    rules = [("Missing cells", info["missing"].sum() / max(df.size, 1), 1, 35),
             ("Duplicate rows", dups / max(rows, 1), 1, 20),
             ("Unusual values", stats["iqr_outliers"].sum() / values, 1, 15),
             ("Empty or constant columns", (empty | constant).sum() / ncol, .5, 10),
             ("Repeated information", len({p[1] for p in pairs}) / ncol, .25, 10),
             ("Messy formatting", len(bad_format) / ncol, .25, 10)]
    score_table = pd.DataFrame([(n, round(r * 100, 2), w, cap, round(min(cap, r * 100 * w), 2))
                                for n, r, w, cap in rules],
                               columns=["rule", "rate_pct", "weight", "cap", "penalty"])
    score = max(0, round(100 - score_table["penalty"].sum())) if rows else 0
    order = {"High": 0, "Medium": 1, "Low": 2, "Info": 3}
    findings.sort(key=lambda f: order[f[0]])
    return info, stats, masks, pearson, findings, multi, score_table, score, dups


def box(title, text, color="#1D4ED8", big=""):
    st.markdown(f'<div class="box" style="border-left-color:{color}"><div class="big">{big}</div>'
                f'<b>{escape(title)}</b><br>{escape(text)}</div>', unsafe_allow_html=True)


def table(df):
    view = df.copy()
    for c in text_cols(view):
        view[c] = view[c].map(lambda v: None if pd.isna(v) else str(v))
    st.dataframe(view)


def chart(fig):
    fig.update_layout(template="plotly_white", paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
                      font_color="#111827", margin=dict(l=10, r=10, t=50, b=10))
    st.plotly_chart(fig, theme=None)


def go(step):
    st.session_state["step"] = step


def start_over():
    st.session_state.clear()


STEPS = ["1. Upload", "2. Health check", "3. Explore", "4. Fix and download"]
step = st.session_state.get("step", 0)
has_file = "file" in st.session_state
st.title("🩺 DataDoctor")
st.write("Find problems in your spreadsheet and fix them, one step at a time.")
for i, (col, label) in enumerate(zip(st.columns(4), STEPS)):
    col.button(label, key=f"nav{i}", on_click=go, args=(i,), disabled=i > 0 and not has_file,
               type="primary" if i == step else "secondary")
st.progress((step + 1) / 4)

if step == 0:
    st.header("Choose your file")
    st.write("Pick an Excel or CSV file. The first row should contain the column names. "
             "Your original file is never changed.")
    up = st.file_uploader("Drag a file here or browse", type=["csv", "xlsx", "xls"])
    if up is not None:
        new = (up.name, up.getvalue())
        if st.session_state.get("file") != new:
            st.session_state["file"] = new
            st.rerun()  # unlocks the step buttons straight away
    if "file" in st.session_state:
        box("File ready", st.session_state["file"][0], "#15803D")
        st.button("Check my data", type="primary", on_click=go, args=(1,))
    st.stop()

name, data = st.session_state["file"]
try:
    sheet = None
    if not name.lower().endswith(".csv"):
        with pd.ExcelFile(io.BytesIO(data)) as book:
            sheet = st.selectbox("Which sheet?", book.sheet_names)
    raw = load(name, data, sheet)
    if raw.shape[1] == 0:
        raise ValueError("no columns found")
except Exception as err:
    st.error(f"This file could not be read. Try saving it again as CSV or Excel. Details: {err}")
    st.button("Choose another file", on_click=start_over)
    st.stop()

df = normalize(raw)
info, stats, masks, corr, findings, _, rules, score, dups = analyze(df, 0.9)
report = pd.concat([info.assign(section="columns"), stats.assign(section="numbers"),
                    rules.assign(section="score"),
                    pd.DataFrame(findings, columns=["importance", "problem", "advice"]).assign(section="problems"),
                    pd.DataFrame({"section": ["summary"], "score": [score], "repeated_rows": [dups]})])

if step == 1:
    st.header("Your results")
    if df.empty:
        box("No data rows", "The file has column names but nothing underneath.", "#B91C1C", "0 / 100")
    elif score >= 85:
        box("Good shape", "Only minor checks may be needed.", "#15803D", f"{score} / 100")
    elif score >= 60:
        box("Needs some attention", "Read the problems below before using this data.", "#B45309", f"{score} / 100")
    else:
        box("Needs a lot of work", "Fix the problems below before using this data.", "#B91C1C", f"{score} / 100")
    a, b, c, d = st.columns(4)
    a.metric("Rows", f"{len(df):,}")
    b.metric("Columns", df.shape[1])
    c.metric("Blank cells", f"{int(info['missing'].sum()):,}")
    d.metric("Repeated rows", dups)
    st.subheader("What we found")
    if not findings:
        st.success("These checks found no problems.")
    labels = {"High": ("Fix first", "#B91C1C"), "Medium": ("Should check", "#B45309"),
              "Low": ("Worth a look", "#1D4ED8"), "Info": ("Good to know", "#4B5563")}
    for i, (level, title, advice) in enumerate(findings):
        if i == 6:
            break
        box(f"{labels[level][0]}: {title}", advice, labels[level][1])
    if len(findings) > 6:
        with st.expander(f"Show {len(findings) - 6} more"):
            for level, title, advice in findings[6:]:
                box(f"{labels[level][0]}: {title}", advice, labels[level][1])
    with st.expander("How is the score worked out?"):
        st.write("Start at 100 and subtract the points lost. Each problem has a maximum.")
        table(rules.rename(columns={"rule": "problem", "rate_pct": "how common (%)",
                                    "weight": "points per 1%", "cap": "most lost", "penalty": "points lost"}))
    with st.expander("Technical details (column types, memory)"):
        st.write(f"Memory used: {raw.memory_usage(deep=True).sum() / 1024**2:.2f} MB")
        table(info)
        table(stats)
    st.download_button("Download this report", report.to_csv(index=False).encode("utf-8-sig"),
                       "health_report.csv", "text/csv")
    st.button("Next: explore the data", type="primary", on_click=go, args=(2,))

elif step == 2:
    st.header("Look at your data")
    view = st.radio("What would you like to see?", ["The table", "One column", "Blank cells",
                    "Unusual values", "Columns that move together"], horizontal=True)
    if view == "The table":
        query = st.text_input("Search for a word or number")
        shown = raw
        if query:
            shown = raw[raw.astype(str).apply(lambda s: s.str.contains(query, case=False, regex=False)).any(axis=1)]
        st.caption(f"{len(shown):,} rows found. Up to 1,000 are shown.")
        table(shown.head(1000))
    elif view == "One column":
        col = st.selectbox("Pick a column", df.columns)
        if df[col].isna().all():
            st.info("This column is completely empty.")
        elif col in numeric(df):
            st.write("Taller bars mean more rows have values in that range.")
            chart(px.histogram(df, x=col, color_discrete_sequence=["#1D4ED8"]))
        else:
            st.write("The 15 most common entries.")
            top = df[col].dropna().astype(str).value_counts().head(15)
            chart(px.bar(x=top.values, y=top.index, orientation="h", labels={"x": "Rows", "y": col},
                         color_discrete_sequence=["#1D4ED8"]))
    elif view == "Blank cells":
        st.write("Longer bars mean more of that column is blank.")
        chart(px.bar(info, x="missing_pct", y="column", orientation="h", range_x=[0, 100],
                     labels={"missing_pct": "Blank (%)", "column": ""}, color_discrete_sequence=["#B91C1C"]))
    elif view == "Unusual values":
        if not masks:
            st.info("There are no number columns to check.")
        else:
            col = st.selectbox("Pick a number column", list(masks))
            st.write(f"{len(masks[col])} unusual values. Dots outside the lines are far from the rest. "
                     "They are not always mistakes.")
            chart(px.box(df, x=col, color_discrete_sequence=["#1D4ED8"]))
            table(df.loc[masks[col]].head(500))
    elif corr.shape[0] < 2:
        st.info("This needs at least two number columns whose values vary.")
    else:
        st.write("Near 1: rise together. Near -1: one rises as the other falls. Near 0: little straight-line link.")
        fig, ax = plt.subplots(figsize=(8, 6))
        sns.heatmap(corr.iloc[:12, :12], vmin=-1, vmax=1, cmap="vlag", annot=True, fmt=".2f", ax=ax)
        fig.tight_layout()
        st.pyplot(fig)
        plt.close(fig)
    st.button("Next: fix the problems", type="primary", on_click=go, args=(3,))

else:
    st.header("Fix and download")
    st.write("Tick what you want changed. This makes a new copy.")
    trim = st.checkbox("Remove extra spaces", True, help="Also treats empty-looking cells as blank.")
    drop_dup = st.checkbox(f"Remove repeated rows ({dups} found)")
    drop_cols = st.checkbox("Remove columns that are empty or always the same")
    fix = st.checkbox("Turn text into numbers", help="Entries that are not numbers become blank.")
    how = st.radio("What should happen to blank cells?",
                   ["Keep them blank", "Fill with a typical value", "Remove those rows"],
                   captions=["Nothing is changed.", "Middle number, or most common word.",
                             "Any row with a blank is deleted."])
    out = normalize(raw) if trim else raw.copy()
    if trim:
        for c in text_cols(out):
            out[c] = out[c].map(lambda v: v.strip() if isinstance(v, str) else v)
    if fix:
        for c in text_cols(out):
            parsed = as_number(out[c])
            if parsed is not None:
                out[c] = parsed.reindex(out.index)
    if drop_cols and len(out) > 1:
        out = out[[c for c in out if out[c].nunique(dropna=False) > 1]]
    if drop_dup:
        out = out.drop_duplicates()
    filled = [c for c in out if out[c].notna().any()]
    if how == "Remove those rows":
        out = out.dropna(subset=filled)
    elif how == "Fill with a typical value":
        for c in filled:
            if out[c].isna().any():
                if c in numeric(out):
                    out[c] = out[c].astype(float).fillna(out[c].median())
                else:
                    out[c] = out[c].fillna(out[c].mode().iloc[0])
    if drop_dup:
        out = out.drop_duplicates()
    box("Your new copy", f"{len(out):,} rows (was {len(raw):,}) and {out.shape[1]} columns (was {raw.shape[1]}).", "#15803D")
    table(out.head(50))
    st.download_button("Download cleaned file", out.to_csv(index=False).encode("utf-8-sig"),
                       "cleaned_data.csv", "text/csv", type="primary")
    st.button("Start over with another file", on_click=start_over)
