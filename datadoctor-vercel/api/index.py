import io, os, sys
from typing import Literal
import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError

sys.path.insert(0, os.path.dirname(__file__))
import _services as s

# Stateless: every request carries the file, so any serverless instance can answer it.
app = FastAPI(title="DataDoctor")
MAX_BYTES = 4 * 1024 * 1024  # Vercel caps request and response bodies at 4.5 MB

class Options(BaseModel):
    remove_duplicates: bool = False
    drop_columns: list[str] = Field(default_factory=list)
    numeric_method: Literal["none", "mean", "median", "constant"] = "none"
    numeric_constant: float = 0
    categorical_method: Literal["none", "mode", "constant"] = "none"
    categorical_constant: str = "Unknown"
    drop_missing_rows: bool = False
    remove_outliers: bool = False

def read(file: UploadFile):
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES: raise HTTPException(413, "File is larger than 4 MB.")
    try: return s.load(file.filename or "", raw), len(raw)
    except Exception as e: raise HTTPException(400, f"Could not read file: {e}")

def cleaned(df, options: str):
    try: return s.clean(df, Options.model_validate_json(options))
    except (ValidationError, ValueError) as e: raise HTTPException(400, str(e))

@app.post("/api/analyze")
def analyze(file: UploadFile = File(...)):
    df, size = read(file)
    return dict(name=file.filename, size=size, columns=list(df.columns), overview=s.overview(df),
                profile=s.profile(df), findings=s.findings(df), corr=s.correlations(df))

@app.post("/api/preview")
def preview(file: UploadFile = File(...), page: int = Form(1), search: str = Form("")):
    df, _ = read(file)
    if search:
        hit = pd.Series(False, index=df.index)
        for c in df: hit |= df[c].astype(str).str.contains(search, case=False, regex=False, na=False)
        df = df[hit]
    page, size = max(page, 1), 15
    part = df.iloc[(page - 1) * size: page * size]
    rows = [[None if pd.isna(v) else str(v) for v in r] for r in part.itertuples(index=False)]
    return dict(columns=list(df.columns), rows=rows, total=len(df))

@app.post("/api/clean")
def clean(file: UploadFile = File(...), options: str = Form(...)):
    df, _ = read(file)
    return dict(before=s.overview(df), after=s.overview(cleaned(df, options)))

def attach(data, name, kind):
    if len(data) > MAX_BYTES: raise HTTPException(413, "The result is over 4 MB, too large to download here. Try the other format or drop columns.")
    return Response(data, media_type=kind, headers={"Content-Disposition": f'attachment; filename="{name}"'})

@app.post("/api/download")
def download(file: UploadFile = File(...), options: str = Form(...), format: Literal["csv", "xlsx"] = Form("csv")):
    d = cleaned(read(file)[0], options)
    if format == "csv": return attach(d.to_csv(index=False).encode("utf-8-sig"), "cleaned.csv", "text/csv")
    b = io.BytesIO()
    try: d.to_excel(b, index=False)
    except Exception as e: raise HTTPException(400, f"Excel export failed: {e}. Use CSV instead.")
    return attach(b.getvalue(), "cleaned.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

@app.post("/api/report")
def report(file: UploadFile = File(...)):
    df, _ = read(file); q = s.score(df)
    rows = [dict(severity="score", column="", title=f"Health score {q['score']}/100", explanation="")]
    rows += [dict(severity="deduction", column="", title=p["name"], explanation=f"-{p['lost']} of {p['max']}") for p in q["parts"]]
    r = pd.DataFrame(rows + s.findings(df)).fillna("").map(lambda x: "'" + x if str(x).startswith(("=", "+", "-", "@")) else x)
    return attach(r.to_csv(index=False).encode("utf-8-sig"), "quality_report.csv", "text/csv")
