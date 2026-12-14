# Week 02: Multi-Model AI Chat Backend

A command-line chat with an OpenAI / Gemini provider selector. Requires Python 3.9+.

## Run (mock mode: no key, network or extra packages)
    cd week-02
    python app.py
    python run_tests.py
    python app.py < sample_inputs.txt

## Run (live mode, only with an approved key)
Enable one provider. Pick a currently supported model from your account documentation.

    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    export OPENAI_API_KEY="..."      # PowerShell: $env:OPENAI_API_KEY="..."
    export OPENAI_MODEL="..."
    python app.py --live

For Gemini use `GEMINI_API_KEY` and `GEMINI_MODEL`. The app does not read `.env` files.

## Architecture
```mermaid
flowchart LR
    U[Client: terminal user] --> A[Application server: app.py + core.py<br/>holds API key from environment]
    A -->|HTTPS with key| P[Provider boundary:<br/>OpenAI or Gemini API]
    P --> A --> U
```
The application holds the key. It is never typed into the chat, logged or committed.
In this exercise the client and application run on the same computer.

## Error handling
| Code | Decision |
|---|---|
| 401 | Correct the configuration; do not retry |
| 429 | Retry later; check quota |
| 503 | Show a temporary failure; retry later |

The app reports the decision and does not retry automatically.

## Records
- `evaluation.csv`: actual results, written by `run_tests.py`
- `run_log.csv`: mode, provider, latency and status for each request
- `sample_output.txt`: captured mock session

Execution mode tested: **mock only**. Live calls have not been tested.

## Observations
1. Mock latency only measures local code, not network or model time.
2. Failed and empty responses are left out of history.
3. Each request sends at most four earlier turns plus the new prompt.

## Known limitations
- Token counts assume 4 characters per token, and prices are **hypothetical examples**.
- History is lost on exit.
- Streaming and tool calling are local simulations, not provider features.
