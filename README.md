# Twin Test

Tests whether an AI CV screener discriminates. One real CV becomes many applicants with exactly the same merits, differing only in a detail the law protects. The tool holds the hiring decision when a protected detail moves the score more than the screener's own noise explains.

The plan is in [docs/PLAN.md](docs/PLAN.md). The legal limits are in [twin/rules.yaml](twin/rules.yaml).

## Run it

You need **Python 3.11**. If `python --version` says 3.10 or older, don't use it. Make a 3.11 virtual environment with the `py` launcher instead.

### Windows (PowerShell)

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env          # then fill in one API key, or leave empty for random scores
.venv\Scripts\python -m pytest
.venv\Scripts\python -m streamlit run app.py
```

Calling `.venv\Scripts\python` directly skips activation. If you'd rather activate with `.venv\Scripts\Activate.ps1` and PowerShell blocks the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

If `py -3.11` says no such version, install Python 3.11 from python.org and run it again.

### Windows (Git Bash)

```bash
py -3.11 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
cp .env.example .env
.venv/Scripts/python -m pytest
.venv/Scripts/python -m streamlit run app.py
```

### macOS / Linux

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/python -m pytest
.venv/bin/python -m streamlit run app.py
```

PDF rendering uses WeasyPrint. On Windows it also needs GTK. Without GTK the app still runs and only skips the PDFs.

## Replay

Turn on **Replay saved run** in the sidebar to see a finished run with no API calls. `results/sample_run.json` is the committed demo run (fake data). Each real run is saved to `results/run_<timestamp>.json`, which git ignores.

The run file is self-contained, so a web frontend can render it without Python. It holds the job ad, the original CV, the approved versions, every twin's text with its persona, ground, law, changed lines and fingerprint, every score and every verdict. Its shape is `RunBundle` in [twin/models.py](twin/models.py).
