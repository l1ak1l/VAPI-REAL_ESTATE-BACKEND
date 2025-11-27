import os
import requests
import statistics
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional


class VapiMetricsService:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("VAPI_API_KEY")
        if not self.api_key:
            raise ValueError("API key not provided and VAPI_API_KEY environment variable not set")

        self.base_url = "https://api.vapi.ai"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def get_calls(self, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Retrieve call data from the Vapi API and optionally filter by date range.
        """
        url = f"{self.base_url}/call"
        params = {"limit": limit}
        response = requests.get(url, headers=self.headers, params=params)

        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            error_details = response.text.strip()
            raise requests.HTTPError(
                f"Vapi get_calls failed ({response.status_code}): {error_details or response.reason}",
                response=response,
                request=exc.request,
            ) from exc

        calls = response.json()
        if start_date or end_date:
            calls = self._filter_calls_by_date(calls, start_date, end_date)

        return calls

    def calculate_metrics(self, calls: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Calculate summary metrics from call data.
        """
        total_calls = len(calls)
        successful_calls = 0
        durations: List[float] = []
        successful_call_ids: List[str] = []
        success_series: List[Dict[str, Any]] = []

        for call in calls:
            if call.get("status") == "completed":
                successful_calls += 1
                if call_id := call.get("id"):
                    successful_call_ids.append(call_id)

            success_flag = self._extract_success_flag(call)
            if success_flag is not None:
                success_series.append(
                    {
                        "call_id": call.get("id"),
                        "success": success_flag,
                        "started_at": call.get("startedAt"),
                    }
                )

            duration = call.get("duration")
            if duration:
                durations.append(duration)
            else:
                started_at = self._parse_timestamp(call.get("startedAt"))
                ended_at = self._parse_timestamp(call.get("endedAt"))
                if started_at and ended_at:
                    durations.append((ended_at - started_at).total_seconds())

        success_rate = (successful_calls / total_calls) * 100 if total_calls else 0
        avg_duration = statistics.mean(durations) if durations else 0

        return {
            "total_calls": total_calls,
            "successful_calls": successful_calls,
            "success_rate": success_rate,
            "average_duration": avg_duration,
            "min_duration": min(durations) if durations else 0,
            "max_duration": max(durations) if durations else 0,
            "successful_call_ids": successful_call_ids,
            "success_series": success_series,
        }

    def get_metrics(self, days: int = 30, limit: int = 100, summary_count: int = 5) -> Dict[str, Any]:
        """
        Fetch recent calls and return calculated metrics.
        """
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=days)

        calls = self.get_calls(start_date=start_date, end_date=end_date, limit=limit)
        metrics = self.calculate_metrics(calls)
        summaries = self._build_call_summaries(calls, summary_count)
        metrics.update(
            {
                "start_date": self._format_timestamp(start_date),
                "end_date": self._format_timestamp(end_date),
                "sample_size": len(calls),
                "call_summaries": summaries,
            }
        )
        return metrics

    def _build_call_summaries(self, calls: List[Dict[str, Any]], count: int) -> List[Dict[str, Any]]:
        summaries: List[Dict[str, Any]] = []
        for call in calls[:count]:
            summary_text = self._extract_summary(call)
            success_flag = self._extract_success_flag(call)
            summaries.append(
                {
                    "id": call.get("id"),
                    "status": call.get("status"),
                    "started_at": call.get("startedAt"),
                    "ended_at": call.get("endedAt"),
                    "duration": call.get("duration"),
                    "language": call.get("language"),
                    "participant": call.get("participant"),
                    "summary": summary_text,
                    "success": success_flag,
                }
            )
        return summaries

    def _extract_summary(self, call: Dict[str, Any]) -> Optional[str]:
        analysis = call.get("analysis") or {}
        return analysis.get("summary") or call.get("summary")

    def _format_timestamp(self, dt: datetime) -> str:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt.isoformat(timespec="seconds").replace("+00:00", "Z")

    def _filter_calls_by_date(
        self,
        calls: List[Dict[str, Any]],
        start_date: Optional[datetime],
        end_date: Optional[datetime],
    ) -> List[Dict[str, Any]]:
        start = self._ensure_timezone(start_date) if start_date else None
        end = self._ensure_timezone(end_date) if end_date else None

        filtered: List[Dict[str, Any]] = []
        for call in calls:
            created_at = self._parse_timestamp(call.get("createdAt")) or self._parse_timestamp(call.get("startedAt"))
            if not created_at:
                continue
            if start and created_at < start:
                continue
            if end and created_at > end:
                continue
            filtered.append(call)
        return filtered

    def _ensure_timezone(self, dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    def _parse_timestamp(self, ts: Optional[str]) -> Optional[datetime]:
        if not ts or not isinstance(ts, str):
            return None
        try:
            return datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            return None

    def _extract_success_flag(self, call: Dict[str, Any]) -> Optional[bool]:
        analysis = call.get("analysis") or {}
        success_flag = analysis.get("successEvaluation")
        if isinstance(success_flag, bool):
            return success_flag
        if isinstance(success_flag, str):
            lowered = success_flag.strip().lower()
            if lowered in {"true", "false"}:
                return lowered == "true"
        return None

