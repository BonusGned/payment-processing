from fastapi import FastAPI

from src.api.routes import router


def create_app() -> FastAPI:
    app = FastAPI(title="Payment Processing Service", version="1.0.0")
    app.include_router(router)

    return app
