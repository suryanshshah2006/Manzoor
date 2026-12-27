# Manzoor

Voice-first assistant for one regulatory journey: a mock GST registration (FORM GST REG-01) for a
proprietorship. It never makes a real government submission. See `CLAUDE.md` for the project rules.

## Setup (Windows PowerShell)

Needs Python 3.11 (`py -0p` lists installed versions).

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
Copy-Item .env.example .env   # then fill in keys; .env is git-ignored
```

If activation is blocked, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Lint and test

```powershell
ruff check .
pytest --cov=manzoor_rules --cov=manzoor_agents --cov=manzoor_api --cov-branch   # fails below 100% branch coverage
```

## Run the web demo

Set `LLM_PROVIDER=gemini` and `LLM_API_KEY` in `.env`, then:

```powershell
python tools/serve.py
```

Open http://127.0.0.1:8000 (it binds 127.0.0.1 only). Synthetic answers only: sessions live in
memory for 30 minutes and nothing is submitted anywhere. `/health` returns `{"status":"ok"}`.
