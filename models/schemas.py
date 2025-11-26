from pydantic import BaseModel
from typing import Optional, Any, List


class CallArtifactsResponse(BaseModel):
    call_id: str
    transcript: Optional[Any] = None
    recording_url: Optional[str] = None
    log_url: Optional[str] = None
    pcap_url: Optional[str] = None
    messages: Optional[Any] = None
    nodes: Optional[Any] = None


class CallListResponse(BaseModel):
    calls: List[dict]
    count: int


class TranscriptItem(BaseModel):
    call_id: str
    transcript: Optional[Any] = None


class RecentTranscriptsResponse(BaseModel):
    count: int
    transcripts: List[TranscriptItem]