import logging

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.routes import alerts, assistant, connections, devices, stats

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="NIDS API")


@app.exception_handler(psycopg.Error)
async def db_error(_: Request, exc: psycopg.Error):
    logging.getLogger("nids").error("database error: %s", exc)
    return JSONResponse(status_code=503, content={"detail": "database unavailable"})


for module in (stats, devices, connections, alerts, assistant):
    app.include_router(module.router)
