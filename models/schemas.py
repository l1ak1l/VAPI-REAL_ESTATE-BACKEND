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


class CallSummary(BaseModel):
    id: Optional[str] = None
    status: Optional[str] = None
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    duration: Optional[float] = None
    language: Optional[str] = None
    participant: Optional[Any] = None
    summary: Optional[str] = None
    success: Optional[bool] = None


class SuccessDataPoint(BaseModel):
    call_id: Optional[str] = None
    success: Optional[bool] = None
    started_at: Optional[str] = None


class CallMetricsResponse(BaseModel):
    total_calls: int
    successful_calls: int
    success_rate: float
    average_duration: float
    min_duration: float
    max_duration: float
    start_date: str
    end_date: str
    sample_size: int
    successful_call_ids: List[str]
    call_summaries: List[CallSummary]
    success_series: List[SuccessDataPoint]