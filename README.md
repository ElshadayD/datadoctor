# DataDoctor

Python 3.10+.

    python -m venv .venv
    source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    python app.py

Open http://localhost:8501.

Score = 100 minus capped penalties (rate x weight); the Dashboard lists each rule.
The weights are a judgement call, not a standard.
