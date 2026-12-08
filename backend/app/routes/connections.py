from fastapi import APIRouter

from app.db import query

router = APIRouter()


@router.get("/connections")
def connections():
    # Newest 1000. The frontend filters/paginates this array; add limit/offset params
    # (and update frontend/src/lib/backend.js) before returning more.
    return query("""
        SELECT id, source_ip, source_port, destination_ip, destination_port,
               protocol, packets, bytes, classification, last_seen
        FROM flows ORDER BY last_seen DESC LIMIT 1000""")
