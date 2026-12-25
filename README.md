# DataDoctor: Automated Dataset Health Checker

Requires Python 3.10 or newer. Put `app.py` and `requirements.txt` in one folder and open a terminal there.

## Install
Windows (PowerShell):

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt

macOS / Linux:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

## Run

    streamlit run app.py --theme.primaryColor "#0F766E" --browser.gatherUsageStats false

Open http://localhost:8501. Internet is needed only to install the packages.

## Quality score
The score is 100 minus these penalties (each is rate × weight, capped):

| Rule | Points per 1% | Maximum |
|---|---|---|
| Missing cells | 1.0 | 40 |
| Duplicate rows | 1.0 | 20 |
| Outlier values | 1.0 | 15 |
| Empty or constant columns | 0.5 | 15 |
| Redundant correlated columns | 0.25 | 10 |

The weights are a judgement call, not a standard. Edit `rules` in `app.py` to suit your data.
A dataset with no rows scores 0.
