# DataDoctor

**A dataset health checker that helps identify data quality issues before analysis or machine learning.**

DataDoctor analyzes uploaded datasets and evaluates their overall quality using a transparent, rule-based scoring system. It detects common data quality problems, including missing values, duplicate records, outliers, constant columns, and inconsistent categorical values.

The tool provides an overall dataset health score out of 100, helping users quickly understand where their data needs attention.

## Features

- **Dataset health scoring:** Assigns an overall quality score based on detected data issues.
- **Missing value detection:** Identifies missing cells and measures their proportion across the dataset.
- **Duplicate detection:** Finds duplicate rows that may affect analysis and model training.
- **Outlier detection:** Uses the Interquartile Range (IQR) method to identify potential numerical outliers.
- **Constant column detection:** Identifies features containing only one unique value.
- **Category consistency checks:** Detects categorical values that differ only in capitalization or whitespace.
- **Multiple file formats:** Supports CSV and Excel uploads.
- **Automatic data cleanup:** Temporary uploaded data is stored in memory and automatically expires.

## How It Works

1. Upload a CSV or Excel dataset.
2. DataDoctor examines the dataset for common quality issues.
3. Each issue contributes to a deduction from the initial score of 100.
4. The tool calculates an overall dataset health score.
5. Review the detected issues and identify areas that need cleaning.

## Dataset Health Scoring

DataDoctor starts with a score of 100 and deducts points according to the severity of detected issues.

| Quality check | Maximum deduction | Full deduction at |
|---|---:|---:|
| Missing cells | 30 points | 30% of all cells |
| Duplicate rows | 20 points | 20% of all rows |
| IQR outliers | 15 points | 10% of numerical values |
| Constant columns | 15 points | 25% of columns |
| Inconsistent categories | 20 points | 25% of columns |

Each deduction increases linearly with the proportion of the corresponding issue and is capped at its maximum deduction.

A dataset with no rows receives a score of 0.

## Technology Stack

- **Backend:** Python, FastAPI
- **Frontend:** React
- **Data processing:** pandas, NumPy
- **Development server:** Uvicorn
- **Frontend tooling:** Node.js, npm

## Getting Started

### Requirements

- Python 3.10 or later
- Node.js and npm

### Backend Setup

Open a terminal:

```bash
cd backend

python -m venv .venv
source .venv/bin/activate
```

On Windows:

```bash
.venv\Scripts\activate
```

Install dependencies and start the backend:

```bash
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

The backend will be available at:

`http://localhost:8000`

### Frontend Setup

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the application at:

`http://localhost:5173`

## Deployment

DataDoctor supports separate frontend and backend deployment.

**Backend**

Deploy the FastAPI application to a Python-compatible hosting platform and use:

```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```

Configure the `CORS_ORIGINS` environment variable with your frontend URL.

Use a single worker because uploaded data is stored in memory.

**Frontend**

Configure `VITE_API_URL` with your deployed backend URL, then build the application:

```bash
npm run build
```

Deploy the generated `dist/` directory to a static hosting provider.

## Input Constraints and Limitations

- Maximum upload size: 20 MB.
- Supported formats: CSV and Excel.
- Only the first worksheet is processed for Excel files.
- Uploaded data is stored temporarily in memory.
- Data expires after one hour and is purged on the next request or upload.
- Restarting the backend clears stored data.
- The scoring system uses predefined thresholds and does not replace domain-specific data validation.
- IQR-based outlier detection identifies potential anomalies, not necessarily erroneous observations.

## Security Considerations

DataDoctor does not currently include user authentication. Before deploying it publicly or processing sensitive datasets, implement appropriate authentication, access controls, upload restrictions, and additional security measures.

---

**DataDoctor — Understand your data quality before it becomes a problem.**
