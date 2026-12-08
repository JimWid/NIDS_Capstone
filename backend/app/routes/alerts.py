from fastapi import APIRouter

from app.db import query

router = APIRouter()


@router.get("/alerts")
def alerts():
    return query("""
        SELECT id, title, severity, source_ip, destination_ip, detector, status,
               ts AS timestamp, description, recommendation
        FROM alerts ORDER BY ts DESC LIMIT 500""")
