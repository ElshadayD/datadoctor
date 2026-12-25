# DataDoctor
Dataset health checker: React + Vite frontend, FastAPI backend, deployable to Vercel.

## Deploy to Vercel
1. Push this folder's contents to a GitHub repository (`vercel.json` must be at the top level).
2. On vercel.com choose Add New > Project, import the repository, keep the defaults and click Deploy.

No environment variables are needed.

## Run locally (Python 3.10+, Node 18+)
    pip install -r requirements.txt uvicorn
    uvicorn api.index:app --port 8000
    # second terminal
    npm install
    npm run dev

## API (all POST, multipart with `file`)
`/api/analyze`, `/api/preview`, `/api/clean`, `/api/download`, `/api/report`

## Scoring (100 minus deductions)
Each deduction grows linearly and is capped at the threshold.

| Category | Points | All lost at |
|---|---|---|
| Missing cells | 30 | 30% of cells |
| Duplicate rows | 20 | 20% of rows |
| IQR outliers | 15 | 10% of numeric values |
| Constant columns | 15 | 25% of columns |
| Inconsistent categories (case/spacing) | 20 | 25% of columns |

A dataset with no rows scores 0.

## Limits
4 MB files (Vercel caps bodies at 4.5 MB); first Excel sheet only. The server stores nothing. No authentication.
