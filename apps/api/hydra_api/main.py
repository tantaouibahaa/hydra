from fastapi import FastAPI

from hydra_core.config import get_settings

app = FastAPI(title="Hydra API", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    settings = get_settings()
    return {"status": "ok", "environment": settings.env}

