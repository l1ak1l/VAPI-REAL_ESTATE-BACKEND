from fastapi import APIRouter, HTTPException, Query, Header
from fastapi.responses import StreamingResponse
from typing import Optional, List
from services.vapi_service import VapiService
from services.vapi_metrics import VapiMetricsService
from models.schemas import (
    CallArtifactsResponse,
    CallListResponse,
    RecentTranscriptsResponse,
    TranscriptItem,
    CallMetricsResponse,
)
import io
import os
import zipfile
from datetime import datetime

router = APIRouter(prefix="/api/calls", tags=["calls"])


def get_vapi_service(api_key: Optional[str] = None) -> VapiService:
    """
    Get VapiService instance with API key from header or environment
    """
    if not api_key:
        api_key = os.environ.get('VAPI_API_KEY')
    return VapiService(api_key=api_key)


def get_metrics_service(api_key: Optional[str] = None) -> VapiMetricsService:
    """
    Helper to instantiate VapiMetricsService.
    """
    if not api_key:
        api_key = os.environ.get("VAPI_API_KEY")
    return VapiMetricsService(api_key=api_key)


@router.get("/", response_model=CallListResponse)
async def list_calls(
    limit: int = Query(default=10, ge=1, le=100, description="Number of calls to retrieve"),
    api_key: Optional[str] = Header(None, alias="X-API-Key", description="Vapi API Key")
):
    """
    List recent calls from Vapi
    """
    try:
        service = get_vapi_service(api_key)
        calls = service.list_recent_calls(limit=limit)
        return CallListResponse(calls=calls, count=len(calls))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch calls: {str(e)}")


@router.get("/{call_id}/artifacts", response_model=CallArtifactsResponse)
async def get_call_artifacts(
    call_id: str,
    api_key: Optional[str] = Header(None, alias="X-API-Key", description="Vapi API Key")
):
    """
    Get artifacts for a specific call including transcript, recording URL, etc.
    """
    try:
        service = get_vapi_service(api_key)
        artifacts = service.get_call_artifacts(call_id)
        
        recording_url = service.get_recording_url(artifacts["recording_raw"])
        
        return CallArtifactsResponse(
            call_id=artifacts["call_id"],
            transcript=artifacts["transcript"],
            recording_url=recording_url,
            log_url=artifacts["log_url"],
            pcap_url=artifacts["pcap_url"],
            messages=artifacts["messages"],
            nodes=artifacts["nodes"]
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch artifacts: {str(e)}")


@router.get("/transcripts/recent", response_model=RecentTranscriptsResponse)
async def get_recent_transcripts(
    limit: int = Query(
        default=5,
        ge=1,
        le=20,
        description="Number of most recent transcripts to fetch"
    ),
    api_key: Optional[str] = Header(None, alias="X-API-Key", description="Vapi API Key")
):
    """
    Return transcripts for the most recent conversations (default 5).
    """
    try:
        service = get_vapi_service(api_key)
        calls = service.list_recent_calls(limit=limit)

        transcripts: List[TranscriptItem] = []
        for call in calls:
            call_id = call.get("id")
            if not call_id:
                continue
            artifacts = service.get_call_artifacts(call_id)
            transcripts.append(
                TranscriptItem(
                    call_id=call_id,
                    transcript=artifacts.get("transcript")
                )
            )

        return RecentTranscriptsResponse(count=len(transcripts), transcripts=transcripts)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch transcripts: {str(e)}")


@router.get("/recordings/recent")
async def download_recent_recordings(
    limit: int = Query(
        default=5,
        ge=1,
        le=20,
        description="Number of most recent recordings to include"
    ),
    api_key: Optional[str] = Header(None, alias="X-API-Key", description="Vapi API Key")
):
    """
    Stream a ZIP archive containing audio recordings for the most recent conversations.
    """
    try:
        service = get_vapi_service(api_key)
        calls = service.list_recent_calls(limit=limit)

        memory_file = io.BytesIO()
        files_added = 0

        with zipfile.ZipFile(memory_file, "w", zipfile.ZIP_DEFLATED) as zip_buffer:
            for call in calls:
                call_id = call.get("id")
                if not call_id:
                    continue

                artifacts = service.get_call_artifacts(call_id)
                recording_url = service.get_recording_url(artifacts.get("recording_raw"))

                if not recording_url:
                    continue

                audio_bytes = service.fetch_recording_bytes(recording_url)
                filename = f"recording_{call_id}.wav"
                zip_buffer.writestr(filename, audio_bytes)
                files_added += 1

        if files_added == 0:
            raise HTTPException(status_code=404, detail="No valid recordings found for recent calls")

        memory_file.seek(0)
        archive_name = f"recent_recordings_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}.zip"
        headers = {
            "Content-Disposition": f'attachment; filename="{archive_name}"'
        }

        return StreamingResponse(
            memory_file,
            media_type="application/zip",
            headers=headers
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to download recordings: {str(e)}")


@router.get("/metrics", response_model=CallMetricsResponse)
async def get_call_metrics(
    days: int = Query(default=30, ge=1, le=365, description="Number of days to evaluate"),
    limit: int = Query(default=100, ge=1, le=500, description="Max calls to fetch from Vapi"),
    summary_count: int = Query(default=5, ge=1, le=50, description="Number of most recent call summaries to include"),
    api_key: Optional[str] = Header(None, alias="X-API-Key", description="Vapi API Key"),
):
    """
    Return aggregate metrics for recent calls.
    """
    try:
        service = get_metrics_service(api_key)
        metrics = service.get_metrics(days=days, limit=limit, summary_count=summary_count)
        return CallMetricsResponse(**metrics)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch metrics: {str(e)}")