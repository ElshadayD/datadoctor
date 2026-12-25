# DataDoctor
Dataset health checker: FastAPI + React.

## Run locally (Python 3.10+, Node 18+)
Terminal 1:

    cd backend
    python -m venv .venv
    source .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    uvicorn main:app --reload --port 8000

Terminal 2:

    cd frontend
    npm install
    npm run dev                    # open http://localhost:5173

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

## Deploy
- Backend: any Python host. Start with `uvicorn main:app --host 0.0.0.0 --port $PORT` (one worker, because storage is in memory). Set `CORS_ORIGINS` to the frontend URL.
- Frontend: set `VITE_API_URL` to the backend URL, run `npm run build`, host `dist/`.

## Limits
20 MB uploads; first Excel sheet only; data expires after 1 hour (purged on next request or upload) or on restart. No authentication: add it before hosting sensitive data.
