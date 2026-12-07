"""Backups for the iPhone app: how they're doing (for Settings), and the newest one, compressed, for the phone to keep.
Reading needs a paired device, like every v2 route. Nothing here deletes or restores (that's restore.sh on the Mac)."""
import asyncio

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ... import backups
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


@router.get("/api/v2/backups")
def backup_status() -> dict:
    return backups.status()


@router.get("/api/v2/backups/latest")
async def latest_backup():
    path = await asyncio.to_thread(backups.phone_copy)
    if path is None:
        raise HTTPException(404, "There's no backup yet. The first one runs tonight at 3 am.")
    return FileResponse(path, media_type="application/gzip", filename=path.name)


@router.post("/api/v2/backups/now")
async def backup_now() -> dict:
    """A fresh snapshot for the phone's "Save a copy now". It stays on the Mac; tonight's run copies it away as usual."""
    await asyncio.to_thread(backups.backup_database, offsite=False)
    return backups.status()
