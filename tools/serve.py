"""Start the local web demo on this computer only (127.0.0.1). Synthetic data only.

    python tools/serve.py             # http://127.0.0.1:8000
    python tools/serve.py --port 8001

Reads LLM_PROVIDER, LLM_API_KEY, LLM_MODEL and LLM_THINKING_LEVEL from .env.
"""

import argparse

import uvicorn

HOST = "127.0.0.1"  # never 0.0.0.0: the demo keeps sessions in memory and has no login


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    print(f"Manzoor demo: http://{HOST}:{args.port}  (Ctrl+C to stop)")
    uvicorn.run("manzoor_api.main:app", host=HOST, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
