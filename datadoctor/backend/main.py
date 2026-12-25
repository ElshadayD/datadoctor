import io, os, time, uuid
from typing import Literal
import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field
import services as s

app = FastAPI(title="DataDoctor")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","), allow_methods=["*"], allow_headers=["*"])
STORE: dict = {}
MAX_BYTES, TTL, MAX_SETS = 20 * 1024 * 1024, 3600, 20

class Options(BaseModel):
    remove_duplicates: bool = False
    drop_columns: list[str] = Field(default_factory=list)
    numeric_method: Literal["none", "mean", "median", "constant"] = "none"
    numeric_constant: float = 0
    categorical_method: Literal["none", "mode", "constant"] = "none"
    categorical_constant: str = "Unknown"
    drop_missing_rows: bool = False
    remove_outliers: bool = False

def purge():
    for k in [k for k, v in STORE.items() if time.time() - v["at"] > TTL]: del STORE[k]
    while len(STORE) >= MAX_SETS: del STORE[min(STORE, key=lambda k: STORE[k]["at"])]

def get(i):
    v = STORE.get(i)
    if not v or time.time() - v["at"] > TTL:
        STORE.pop(i, None); raise HTTPException(404, "Dataset expired or not found. Upload it again.")
    return v

@app.post("/api/upload")
def upload(file: UploadFile = File(...)):
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES: raise HTTPException(413, "File is larger than 20 MB.")
    try: df = s.load(file.filename or "", raw)
    except Exception as e: raise HTTPException(400, f"Could not read file: {e}")
    purge(); i = uuid.uuid4().hex
    STORE[i] = dict(df=df, clean=None, at=time.time())
    return dict(id=i, name=file.filename, size=len(raw), columns=list(df.columns))

base = "/api/dataset/{dataset_id}"
@app.get(base + "/overview")
def overview(dataset_id: str): return s.overview(get(dataset_id)["df"])
@app.get(base + "/profile")
def profile(dataset_id: str): return s.profile(get(dataset_id)["df"])
@app.get(base + "/quality")
def quality(dataset_id: str):
    df = get(dataset_id)["df"]; return dict(findings=s.findings(df), **s.score(df))
@app.get(base + "/correlations")
def correlations(dataset_id: str): return s.correlations(get(dataset_id)["df"])

@app.get(base + "/preview")
def preview(dataset_id: str, page: int = 1, size: int = 15, search: str = ""):
    df = get(dataset_id)["df"]
    if search:
        hit = pd.Series(False, index=df.index)
        for c in df: hit |= df[c].astype(str).str.contains(search, case=False, regex=False, na=False)
        df = df[hit]
    page, size = max(page, 1), min(max(size, 1), 100)
    part = df.iloc[(page - 1) * size: page * size]
    rows = [[None if pd.isna(v) else str(v) for v in r] for r in part.itertuples(index=False)]
    return dict(columns=list(df.columns), rows=rows, total=len(df))

@app.post(base + "/clean")
def clean(dataset_id: str, o: Options):
    v = get(dataset_id)
    try: v["clean"] = s.clean(v["df"], o)
    except ValueError as e: raise HTTPException(400, str(e))
    return dict(before=s.overview(v["df"]), after=s.overview(v["clean"]))

def attach(data, name, kind):
    return Response(data, media_type=kind, headers={"Content-Disposition": f'attachment; filename="{name}"'})

@app.get(base + "/download")
def download(dataset_id: str, format: Literal["csv", "xlsx"] = "csv"):
    d = get(dataset_id)["clean"]
    if d is None: raise HTTPException(409, "Clean the dataset before downloading.")
    if format == "csv": return attach(d.to_csv(index=False).encode("utf-8-sig"), "cleaned.csv", "text/csv")
    b = io.BytesIO()
    try: d.to_excel(b, index=False)
    except Exception as e: raise HTTPException(400, f"Excel export failed: {e}. Use CSV instead.")
    return attach(b.getvalue(), "cleaned.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

@app.get(base + "/report")
def report(dataset_id: str):
    df = get(dataset_id)["df"]; q = s.score(df)
    rows = [dict(severity="score", column="", title=f"Health score {q['score']}/100", explanation="")]
    rows += [dict(severity="deduction", column="", title=p["name"], explanation=f"-{p['lost']} of {p['max']}") for p in q["parts"]]
    r = pd.DataFrame(rows + s.findings(df)).fillna("").map(lambda x: "'" + x if str(x).startswith(("=", "+", "-", "@")) else x)
    return attach(r.to_csv(index=False).encode("utf-8-sig"), "quality_report.csv", "text/csv")
