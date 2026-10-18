
"""FFmpeg execution endpoint for n8n integration."""

import logging
import subprocess

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ffmpeg"])


class FFmpegRequest(BaseModel):
    """FFmpeg command request."""
    cmd: list[str] = Field(..., description="FFmpeg command as list of arguments")
    timeout: int = Field(default=300, description="Timeout in seconds")


class FFmpegResponse(BaseModel):
    """FFmpeg execution response."""
    stdout: str
    stderr: str
    returncode: int


@router.post("/ffmpeg", response_model=FFmpegResponse)
async def run_ffmpeg(request: FFmpegRequest) -> FFmpegResponse:
    """Execute an FFmpeg command on the host.
    
    Only allows ffmpeg commands for security.
    """
    if not request.cmd or request.cmd[0] != "ffmpeg":
        raise HTTPException(status_code=403, detail="Only ffmpeg commands allowed")
    
    try:
        result = subprocess.run(
            request.cmd,
            capture_output=True,
            text=True,
            timeout=request.timeout,
        )
        return FFmpegResponse(
            stdout=result.stdout,
            stderr=result.stderr,
            returncode=result.returncode,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=408, detail="FFmpeg command timed out")
    except Exception as exc:
        logger.error("ffmpeg execution failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))
