import json
import logging
import os
from datetime import datetime
from typing import Dict, List, Any

from fastapi import WebSocket


logger = logging.getLogger("vapi-webhook-handler")


class ConnectionManager:
    """
    Manages active WebSocket connections for real-time call updates.
    """

    def __init__(self) -> None:
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(
            "New WebSocket connection. Total connections: %s",
            len(self.active_connections),
        )

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(
                "WebSocket disconnected. Total connections: %s",
                len(self.active_connections),
            )

    async def broadcast(self, message: Dict[str, Any]) -> None:
        """
        Send message to all connected clients.
        """
        disconnected: List[WebSocket] = []

        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as exc:  # pragma: no cover - defensive logging
                logger.error("Error sending message to client: %s", exc)
                disconnected.append(connection)

        # Remove disconnected clients
        for connection in disconnected:
            if connection in self.active_connections:
                self.active_connections.remove(connection)


class ActiveCallStore:
    """
    In-memory store for active calls and their associated events.

    This mirrors the behavior from the original standalone webhook example,
    but is encapsulated so it can be reused across routes.
    """

    def __init__(self) -> None:
        # call_id -> call_data
        self._active_calls: Dict[str, Dict[str, Any]] = {}

    @property
    def active_calls(self) -> Dict[str, Dict[str, Any]]:
        return self._active_calls

    def init_call(self, call_id: str, timestamp: str) -> None:
        self._active_calls[call_id] = {
            "start_time": timestamp,
            "status": "in-progress",
            "transcripts": [],
            "events": [],
            "is_transferred": False,
            "transfer_destination": None,
        }

    def end_call(self, call_id: str) -> None:
        # Mark as ended but keep data in memory until persisted
        if call_id in self._active_calls:
            self._active_calls[call_id]["status"] = "ended"

    def add_event(self, call_id: str, event_type: str, timestamp: str, data: Any) -> None:
        if call_id not in self._active_calls:
            return
        self._active_calls[call_id].setdefault("events", []).append(
            {
                "type": event_type,
                "timestamp": timestamp,
                "data": data,
            }
        )

    def add_transcript(
        self, call_id: str, timestamp: str, role: str, text: str
    ) -> None:
        if call_id not in self._active_calls:
            return
        self._active_calls[call_id].setdefault("transcripts", []).append(
            {
                "timestamp": timestamp,
                "role": role,
                "text": text,
            }
        )

    def set_transfer(
        self,
        call_id: str,
        timestamp: str,
        transfer_info: Dict[str, Any],
        raw_destination: Dict[str, Any],
    ) -> None:
        if call_id not in self._active_calls:
            return

        call = self._active_calls[call_id]
        call["is_transferred"] = True
        call["transfer_destination"] = transfer_info
        call.setdefault("events", []).append(
            {
                "type": "transfer",
                "timestamp": timestamp,
                "destination": raw_destination,
            }
        )

    def set_end_of_call_report(
        self,
        call_id: str,
        summary: str,
        recording_url: str,
        ended_reason: str,
    ) -> None:
        if call_id not in self._active_calls:
            return

        call = self._active_calls[call_id]
        call["summary"] = summary
        call["recording_url"] = recording_url
        call["ended_reason"] = ended_reason

    def get_summary(self) -> List[Dict[str, Any]]:
        summary: List[Dict[str, Any]] = []
        for call_id, call_data in self._active_calls.items():
            summary.append(
                {
                    "call_id": call_id,
                    "start_time": call_data.get("start_time"),
                    "status": call_data.get("status", "in-progress"),
                    "transcript_count": len(call_data.get("transcripts", [])),
                    "is_transferred": call_data.get("is_transferred", False),
                    "transfer_destination": call_data.get("transfer_destination"),
                }
            )
        return summary

    async def save_call_data(self, call_id: str) -> None:
        """
        Save call data to a JSON file and remove it from memory.
        Intended to be called as a FastAPI BackgroundTask.
        """
        if call_id not in self._active_calls:
            return

        call_data = self._active_calls[call_id]

        # Create calls directory if it does not exist
        os.makedirs("calls", exist_ok=True)

        filename = (
            f"calls/call_{call_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        )
        with open(filename, "w", encoding="utf-8") as file:
            json.dump(call_data, file, indent=2)

        logger.info("Call data saved to %s", filename)

        # Clean up memory
        del self._active_calls[call_id]


# Global singletons to be shared across routes
connection_manager = ConnectionManager()
active_call_store = ActiveCallStore()


