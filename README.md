# Smart Campus Streamlit GUI

## Run on Windows
Open this folder in VS Code. In its PowerShell terminal:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

If script activation is blocked:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Streamlit opens in your browser at `http://localhost:8501`.

## Classroom workflow
1. Generate synthetic datasets under **Data Sources & Ingestion**.
2. Ingest files into the raw folder.
3. Inspect missing values, duplicates and negative energy values in **Data Profiling & Quality**.
4. Transform and inspect the processed data.
5. Explore SQLite tables and execute SELECT queries.
6. Visualise building energy and attendance summaries.
7. Review logs and governance notes.

You can also run all stages from **Pipeline Orchestration**.

## Notes
All generated records are fictional. Do not upload identifiable student or confidential institutional data.
The pipeline is batch-oriented and designed for teaching, not production. It recreates SQLite tables on each full run.
Parquet export requires `pyarrow` (included in requirements).
