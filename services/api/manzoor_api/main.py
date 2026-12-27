"""FastAPI entry point. Run with: uvicorn manzoor_api.main:app"""

from fastapi import FastAPI

app = FastAPI(title="Manzoor API")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
