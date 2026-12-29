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
pytest --cov=manzoor_rules --cov=manzoor_speech --cov=manzoor_agents --cov=manzoor_api --cov-branch   # fails below 100% branch coverage
```

## Run the web demo

Set `LLM_PROVIDER=gemini` and `LLM_API_KEY` in `.env`, then:

```powershell
python tools/serve.py
```

Open http://127.0.0.1:8000 (it binds 127.0.0.1 only). Synthetic answers only: sessions live in
memory for 30 minutes and nothing is submitted anywhere. `/health` returns `{"status":"ok"}`.

Voice (optional): set `SARVAM_API_KEY` in `.env` too. Then "Answer by voice" records up to
25 s in the browser, and the play buttons read questions and the upload card aloud. Without
the key the page still works by typing.

Check the Sarvam API by hand (LIVE, billed; writes `smoke.wav`):

```powershell
python tools/speech_smoke.py
```

Check live transcription by hand (LIVE, billed; prints every realtime event, raw JSON too):

```powershell
python tools/stream_smoke.py                          # translit, hi-IN
python tools/stream_smoke.py --param stream_type=...  # try other query parameters
python tools/stream_smoke.py --flush                  # also send {"event": "flush"} before end
```

If the smoke test shows the realtime endpoint needs other query parameters, put them in
`SARVAM_STREAM_PARAMS` in `.env` (URL style, `a=1&b=2`); no code change is needed.

Speech evaluation (LIVE, billed): put your recordings (.wav, .m4a or .mp3, at most 30 s) in
`eval/speech/audio/` (git-ignored), list them in `eval/speech/manifest.csv` (file, fact,
expected value or `unclear`, note), then:

```powershell
python tools/eval_speech.py   # both STT modes -> the intake extraction; writes eval/speech/results.md
```

More speakers and noise: put the same files (01.m4a..12.m4a) in a subfolder per speaker
(`eval/speech/audio/s2/`, ...) and map each folder to a speaker code (S1..S4, never a name)
and `quiet` or `noisy` in `eval/speech/folders.csv` (`.` is the audio folder itself). A folder
that does not exist is skipped; a file missing from a folder that exists stops the eval.
results.md adds counts by speaker and by noise, and S1 quiet vs S1 noisy.

Cost and latency of one case (LIVE, billed): one synthetic Ramesh case through the real app
code (no server started): two typed answers, the first question and the result summary spoken,
one voice answer (`eval/speech/audio/04.m4a`, your own recording; if it is missing, the
spoken first question padded to 5 s, and the report says so), notice fixture 06. Prices, with their sources and check dates, are in
`services/api/manzoor_api/pricing.py`. Set `USD_INR` in `.env` for rupee totals (Gemini is
priced in US dollars); without it the LLM cost is shown in USD only.

```powershell
python tools/cost_case.py   # table per step, total per case, cases per Rs 100; writes eval/cost/results.md
```

Document check (LIVE, billed): one Gemini call per synthetic sample document (Ramesh's para
6A(iii) case), then deterministic checks from the journey's `documents.yaml`. Before any call, a
PNG / JPEG is measured with Pillow (size and sharpness; thresholds in `documents.yaml`
`image_quality`): a clearly blurred or small image is FIX without a call, a borderline one gets
CHECK. Make the samples first (needs Pillow); they are marked "SAMPLE - synthetic, not a real
document" and use invented names only.

```powershell
python tools/make_sample_docs.py   # writes tests/fixtures/documents/ and expected.json
python tools/eval_documents.py     # PASS / SAFE / OVERCLAIM / FAIL per sample; writes eval/documents/results.md
```
