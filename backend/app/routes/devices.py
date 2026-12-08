import os

from fastapi import APIRouter

from app.db import query

router = APIRouter()


def authorized_list() -> list[str]:
    """AUTHORIZED_DEVICES = comma-separated IPs and/or MACs. Everything else is 'unknown'."""
    raw = os.getenv("AUTHORIZED_DEVICES", "")
    return [x.strip().lower() for x in raw.split(",") if x.strip()]


def fetch_devices() -> list[dict]:
    return query("""
        SELECT id, name, ip, mac, os,
          CASE WHEN lower(ip) = ANY(%(a)s::text[]) OR lower(mac) = ANY(%(a)s::text[])
               THEN 'authorized' ELSE 'unknown' END AS authorization,
          CASE WHEN last_seen > now() - interval '5 minutes' THEN 'online' ELSE 'offline' END AS status,
          last_seen
        FROM devices ORDER BY last_seen DESC""", {"a": authorized_list()})


@router.get("/devices")
def devices():
    return fetch_devices()
