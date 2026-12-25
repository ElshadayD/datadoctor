"""DataDoctor: dataset health checker. Run: python app.py"""
import csv, io, sys, warnings
from html import escape

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.express as px
import seaborn as sns
import streamlit as st

if __name__ == "__main__" and not st.runtime.exists():
    from streamlit.web import cli
    sys.argv = ["streamlit", "run", __file__, "--server.address=localhost", "--theme.base=light", "--theme.primaryColor=#5B4BE8",
                "--client.toolbarMode=minimal", "--browser.gatherUsageStats=false"]
    sys.exit(cli.main())

st.set_page_config(page_title="DataDoctor", page_icon="🩺", layout="wide")
INK, VIOLET, MINT, AMBER, ROSE = "#17153B", "#5B4BE8", "#10B981", "#F59E0B", "#F43F5E"
st.markdown(f"""<style>
#MainMenu, footer, [data-testid="stDecoration"], [data-testid="stStatusWidget"], .stDeployButton {{display:none}}
[data-testid="stHeader"] {{background:transparent}}
.stApp {{background:#F5F6FC; color:{INK}; font-family:"Avenir Next","Segoe UI",system-ui,sans-serif}}
.block-container {{max-width:1200px; padding-top:2.5rem}}
[data-testid="stSidebar"] {{background:{INK}}}
[data-testid="stSidebar"] :is(h1,h2,p,label,span) {{color:#EDECFF}}
[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] {{background:#26235A}}
[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] button * {{color:{INK}}}
[data-testid="stSidebar"] [data-baseweb="select"] * {{color:{INK}}}
[data-testid="stSidebar"] [role="radiogroup"] label {{width:100%; padding:9px 14px; border-radius:10px}}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {{background:{VIOLET}}}
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child:not(:only-child) {{display:none}}
.hero {{display:flex; gap:28px; align-items:center; flex-wrap:wrap; padding:28px; border-radius:24px;
 background:linear-gradient(120deg,{INK},#3B2F9E); color:white; margin-bottom:18px}}
.hero h1,.hero p {{color:white; margin:0; padding:0}}
.ring {{width:132px; height:132px; border-radius:50%; display:grid; place-items:center}}
.ring div {{width:104px; height:104px; border-radius:50%; background:{INK}; display:grid; place-items:center;
 font-size:38px; font-weight:700}}
.cards {{display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:14px; margin-bottom:18px}}
.card,.find {{background:white; border-radius:16px; padding:16px 18px; box-shadow:0 6px 20px #17153B0d}}
.card small {{color:#6B6994}} .card b {{display:block; font-size:28px}}
.find {{border-left:6px solid; margin-bottom:10px}}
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
                "Find out why it is missing before choosing to impute or drop.")
        if constant[r.Index]:
            add("Medium", f"{r.column} has one value", "It carries no information for modelling.")
        if rows > 20 and r.unique == rows and r.column not in nums:
            add("Info", f"{r.column} looks like an identifier", "Leave it out of model features.")

    bad_format = set()
    for c in text_cols(df):
        s = df[c].dropna().astype(str)
        if s.empty:
            continue
        if as_number(s) is not None:
            bad_format.add(c)
            add("Medium", f"{c}: numbers stored as text", "Use Fix numeric text on the export page.")
        elif s.str.match(r"^\s*\d{1,4}[-/]\d{1,2}[-/]\d{1,4}").mean() >= 0.9:
            add("Info", f"{c}: dates stored as text", "Parse with an explicit day/month format.")
        if (s != s.str.strip()).any():
            bad_format.add(c)
            add("Low", f"{c}: stray spaces", "Trim whitespace on the export page.")
        if s.str.strip().str.lower().nunique() < s.str.strip().nunique():
            bad_format.add(c)
            add("Medium", f"{c}: inconsistent capitalisation", "Standardise the category labels.")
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
            add("Low", f"{c}: {int(mask.sum())} IQR outliers", "Verify them. They may be genuine.")
        if abs(s.skew()) > 2:
            add("Info", f"{c} is strongly skewed", "Consider a log or power transform.")
    stats = pd.DataFrame(stats, columns=["column", "mean", "median", "std", "min", "max", "skew",
                                         "kurtosis", "lower", "upper", "iqr_outliers",
                                         "robust_z_outliers"])

    usable = [c for c in nums if df[c].nunique() > 1]
    pearson = df[usable].astype(float).corr(min_periods=3)
    pairs = [(a, b, pearson.loc[a, b]) for i, a in enumerate(usable) for b in usable[i + 1:]
             if abs(pearson.loc[a, b]) >= threshold]
    for a, b, r in pairs:
        add("Medium", f"{a} and {b} are highly correlated (r = {r:.2f})", "Consider keeping only one.")
    dups = int(df.duplicated().sum())
    if dups:
        add("High", f"{dups} duplicate rows", "Remove them unless repeats are expected.")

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
             ("IQR outliers", stats["iqr_outliers"].sum() / values, 1, 15),
             ("Empty or constant columns", (empty | constant).sum() / ncol, .5, 10),
             ("Redundant columns", len({p[1] for p in pairs}) / ncol, .25, 10),
             ("Format problems", len(bad_format) / ncol, .25, 10)]
    score_table = pd.DataFrame([(n, round(r * 100, 2), w, cap, round(min(cap, r * 100 * w), 2))
                                for n, r, w, cap in rules],
                               columns=["rule", "rate_pct", "weight", "cap", "penalty"])
    score = max(0, round(100 - score_table["penalty"].sum())) if rows else 0
    order = {"High": 0, "Medium": 1, "Low": 2, "Info": 3}
    findings.sort(key=lambda f: order[f[0]])
    return info, stats, masks, pearson, findings, multi, score_table, score, dups


def cramers_v(df, cols):
    out = pd.DataFrame(np.eye(len(cols)), index=cols, columns=cols)
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            t = pd.crosstab(df[a], df[b]).to_numpy(float)
            v = np.nan
            if min(t.shape) > 1:
                e = np.outer(t.sum(1), t.sum(0)) / t.sum()
                v = np.sqrt(((t - e) ** 2 / e).sum() / (t.sum() * (min(t.shape) - 1)))
            out.loc[a, b] = out.loc[b, a] = v
    return out


def table(df):
    view = df.copy()
    for c in text_cols(view):
        view[c] = view[c].map(lambda v: None if pd.isna(v) else str(v))
    st.dataframe(view)


def chart(fig, height=360):
    fig.update_layout(height=height, template="plotly_white", margin=dict(l=10, r=10, t=45, b=10),
                      paper_bgcolor="white", font_color=INK)
    st.plotly_chart(fig, theme=None)


def cards(items):
    st.markdown('<div class="cards">' + "".join(
        f'<div class="card"><small>{k}</small><b>{v}</b></div>' for k, v in items) + "</div>",
        unsafe_allow_html=True)


def sample():
    g = np.random.default_rng(7)
    n = 300
    age = g.integers(18, 70, n)
    df = pd.DataFrame({"id": [f"P{i:04}" for i in range(n)], "age": age,
                       "income": g.lognormal(9, .7, n).round(),
                       "experience": age - 18 + g.normal(0, 2, n).round(),
                       "city": g.choice(["Adama", "adama", "Hawassa", "Mekelle "], n),
                       "country": "Ethiopia"})
    df.loc[g.choice(n, 40, replace=False), "income"] = np.nan
    return pd.concat([df, df.head(8)]).to_csv(index=False).encode()


# ---------- Interface ----------
st.sidebar.title("🩺 DataDoctor")
up = st.sidebar.file_uploader("Upload CSV or Excel", type=["csv", "xlsx", "xls"])
if up is not None:
    name, data = up.name, up.getvalue()
elif "sample" in st.session_state:
    name, data = st.session_state["sample"]
else:
    st.markdown('<div class="hero"><div><h1>Give your dataset a check-up</h1><p>Upload a CSV or Excel '
                'file in the sidebar. Everything is analysed on the machine running this app.</p></div></div>',
                unsafe_allow_html=True)
    st.button("Try it with sample data", type="primary",
              on_click=lambda: st.session_state.update(sample=("sample.csv", sample())))
    st.stop()
try:
    sheet = None
    if not name.lower().endswith(".csv"):
        with pd.ExcelFile(io.BytesIO(data)) as book:
            sheet = st.sidebar.selectbox("Worksheet", book.sheet_names)
    raw = load(name, data, sheet)
    if raw.shape[1] == 0:
        raise ValueError("no columns found")
except Exception as err:
    st.error(f"Could not read this file: {err}")
    st.stop()

page = st.sidebar.radio("Menu", ["Dashboard", "Findings", "Column explorer", "Relationships",
                                 "Data preview", "Clean and export"], label_visibility="collapsed")
threshold = st.sidebar.slider("Correlation alert level", .7, 1.0, .9, .01)
df = normalize(raw)
info, stats, masks, pearson, findings, multi, score_table, score, dups = analyze(df, threshold)
colors = {"High": ROSE, "Medium": AMBER, "Low": VIOLET, "Info": MINT}

if page == "Dashboard":
    tone = MINT if score >= 85 else AMBER if score >= 60 else ROSE
    verdict = "Healthy" if score >= 85 else "Needs attention" if score >= 60 else "Poor health"
    st.markdown(f'<div class="hero"><div class="ring" style="background:conic-gradient({tone} {score}%,#ffffff25 0)">'
                f'<div>{score}</div></div><div><h1>{verdict}</h1><p>{escape(name)}: quality score out of 100, '
                f'with {len(findings)} findings.</p></div></div>', unsafe_allow_html=True)
    cards([("Rows", f"{len(df):,}"), ("Columns", df.shape[1]), ("Duplicates", dups),
           ("Missing cells", f"{int(info['missing'].sum()):,}"),
           ("Memory", f"{raw.memory_usage(deep=True).sum()/1024**2:.2f} MB")])
    left, right = st.columns(2)
    with left:
        chart(px.bar(score_table, x="penalty", y="rule", orientation="h", title="Points lost",
                     color_discrete_sequence=[VIOLET]))
    with right:
        chart(px.bar(info, x="missing_pct", y="column", orientation="h", title="Missing (%)",
                     color_discrete_sequence=[ROSE]))
    if len(df):
        step = max(1, len(df) // 500)
        chart(px.imshow(df.iloc[::step].isna().astype(int).T, aspect="auto", zmin=0, zmax=1,
                        color_continuous_scale=["#E8E7FB", ROSE], title="Missing-value map (sampled rows)"))
    if len(stats):
        chart(px.bar(stats, x="column", y=["iqr_outliers", "robust_z_outliers"], barmode="group",
                     title="Outliers by method", color_discrete_sequence=[VIOLET, AMBER]))
    st.subheader("Columns and scoring rules")
    table(info)
    table(score_table)

elif page == "Findings":
    st.header("What to fix, most urgent first")
    if not findings:
        st.success("No problems detected by these checks.")
    for level, title, advice in findings:
        st.markdown(f'<div class="find" style="border-color:{colors[level]}"><b>{level}: {escape(title)}</b>'
                    f'<br>{advice}</div>', unsafe_allow_html=True)
    if dups:
        st.subheader("Duplicated rows")
        table(df[df.duplicated(keep=False)].head(500))

elif page == "Column explorer":
    col = st.selectbox("Column", df.columns)
    row = info[info["column"] == col].iloc[0]
    cards([("Type", row["type"]), ("Missing", f"{row['missing_pct']}%"), ("Unique", row["unique"])])
    if df[col].isna().all():
        st.info("This column is empty.")
    elif col in numeric(df):
        chart(px.histogram(df, x=col, marginal="box", color_discrete_sequence=[VIOLET]), 430)
        table(stats[stats["column"] == col])
        st.subheader("Rows with IQR outliers")
        table(df.loc[masks[col]].head(500))
    else:
        top = df[col].dropna().astype(str).value_counts().head(20).rename_axis("value").reset_index(name="count")
        chart(px.bar(top, x="count", y="value", orientation="h", color_discrete_sequence=[VIOLET]), 480)

elif page == "Relationships":
    method = st.radio("Correlation method", ["pearson", "spearman"], horizontal=True)
    if pearson.shape[0] >= 2:
        matrix = df[pearson.columns].astype(float).corr(method=method, min_periods=3)
        chart(px.imshow(matrix, zmin=-1, zmax=1, color_continuous_scale="RdBu_r", text_auto=".2f"), 520)
    else:
        st.info("At least two varying numeric columns are needed for correlation.")
    cats = [c for c in text_cols(df) if 2 <= df[c].nunique() <= 50][:15]
    if len(cats) >= 2:
        chart(px.imshow(cramers_v(df, cats), zmin=0, zmax=1, text_auto=".2f",
                        color_continuous_scale="Purples", title="Category association (Cramér’s V)"), 450)
    st.subheader("Unusual rows across several columns")
    st.caption("Mahalanobis distance, approximate 99% cut-off. Assumes roughly normal data.")
    table(df.loc[multi].head(500)) if multi else st.info("None flagged, or too little data to test.")
    if pearson.shape[0] >= 2 and st.button("Draw pair plot"):
        grid = sns.pairplot(df[list(pearson.columns[:5])].astype(float).head(1000), corner=True,
                            plot_kws={"color": VIOLET}, diag_kws={"color": VIOLET})
        st.pyplot(grid.figure)
        plt.close(grid.figure)

elif page == "Data preview":
    query = st.text_input("Search the original data")
    view = raw
    if query:
        view = raw[raw.astype(str).apply(lambda s: s.str.contains(query, case=False, regex=False)).any(axis=1)]
    st.caption(f"{len(view):,} matching rows, first 1,000 shown")
    table(view.head(1000))

else:
    st.header("Clean a copy of your data")
    trim = st.checkbox("Trim spaces and treat blanks and infinity as missing", True)
    fix = st.checkbox("Fix numeric text (unparseable entries become missing)")
    drop_dup = st.checkbox("Remove duplicate rows")
    drop_cols = st.checkbox("Drop empty and constant columns")
    how = st.selectbox("Missing values", ["Leave as is", "Median or most frequent", "Drop rows"])
    out = raw.copy()
    if trim:
        out = normalize(out)
        for c in text_cols(out):
            out[c] = out[c].map(lambda v: v.strip() if isinstance(v, str) else v)
    if fix:
        for c in text_cols(out):
            parsed = as_number(out[c])
            if parsed is not None:
                out[c] = parsed.reindex(out.index)
    if drop_cols:
        out = out[[c for c in out if out[c].nunique(dropna=False) > 1 or (len(out) < 2 and out[c].notna().any())]]
    if drop_dup:
        out = out.drop_duplicates()
    filled = [c for c in out if out[c].notna().any()]
    if how == "Drop rows":
        out = out.dropna(subset=filled)
    elif how != "Leave as is":
        for c in filled:
            if out[c].isna().any():
                value = out[c].median() if c in numeric(out) else out[c].mode().iloc[0]
                if c in numeric(out):
                    out[c] = out[c].astype(float)
                out[c] = out[c].fillna(value)
    if drop_dup:
        out = out.drop_duplicates()
    cards([("Rows", f"{len(raw):,} → {len(out):,}"), ("Columns", f"{raw.shape[1]} → {out.shape[1]}")])
    table(out.head(100))
    st.download_button("Download cleaned data", out.to_csv(index=False).encode("utf-8-sig"),
                       "cleaned_data.csv", "text/csv", type="primary")
    report = pd.concat([info.assign(section="columns"), stats.assign(section="numeric"),
                        score_table.assign(section="score"),
                        pd.DataFrame(findings, columns=["severity", "finding", "advice"]).assign(section="findings"),
                        pd.DataFrame({"section": ["summary"], "score": [score], "duplicates": [dups]})])
    st.download_button("Download quality report", report.to_csv(index=False).encode("utf-8-sig"),
                       "quality_report.csv", "text/csv")
