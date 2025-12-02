import logging
from datetime import datetime
from typing import Dict, Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Request,
    WebSocket,
    WebSocketDisconnect,
)

from services.call_state import connection_manager, active_call_store


logger = logging.getLogger("vapi-webhook-handler")

router = APIRouter(tags=["webhook"])


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """
    WebSocket endpoint for real-time updates.

    Mirrors the behavior of the original standalone example, but uses
    the shared connection manager and active call store.
    """
    await connection_manager.connect(websocket)

    try:
        # Send current state to newly connected client
        await websocket.send_json(
            {
                "type": "initial_state",
                "active_calls": active_call_store.get_summary(),
                "timestamp": datetime.now().isoformat(),
            }
        )

        # Keep connection alive and listen for ping/pong
        while True:
            data = await websocket.receive_text()
            # Handle any client messages if needed (e.g., heartbeat)
            if data == "ping":
                await websocket.send_text("pong")

    except WebSocketDisconnect:
        connection_manager.disconnect(websocket)
    except Exception as exc:  # pragma: no cover - defensive logging
        logger.error("WebSocket error: %s", exc)
        connection_manager.disconnect(websocket)


@router.post("/webhook")
async def handle_webhook(request: Request, background_tasks: BackgroundTasks) -> Dict[str, Any]:
    """
    Handle incoming webhook events from Vapi.

    This closely follows the provided standalone FastAPI implementation,
    but delegates state to `ActiveCallStore` and broadcasting to
    `ConnectionManager`.
    """
    data = await request.json()

    message = data.get("message") or {}
    message_type = message.get("type")
    call = message.get("call") or {}
    call_id = call.get("id")

    # Create a timestamp for the event
    timestamp = datetime.now().isoformat()

    # Handle status updates (call lifecycle)
    if message_type == "status-update":
        status = message.get("status")
        logger.info("Call %s status: %s", call_id, status)

        if status == "in-progress" and call_id:
            # Initialize tracking for a new call
            active_call_store.init_call(call_id, timestamp)
            logger.info("New call started: %s", call_id)

            await connection_manager.broadcast(
                {
                    "type": "call_started",
                    "call_id": call_id,
                    "timestamp": timestamp,
                    "active_calls": active_call_store.get_summary(),
                }
            )

        elif status == "ended" and call_id:
            active_call_store.end_call(call_id)
            duration = call.get("duration")
            logger.info("Call %s ended. Duration: %ss", call_id, duration)

            await connection_manager.broadcast(
                {
                    "type": "call_ended",
                    "call_id": call_id,
                    "duration": duration,
                    "timestamp": timestamp,
                    "active_calls": active_call_store.get_summary(),
                }
            )

            # Persist call details asynchronously and clean up memory
            background_tasks.add_task(active_call_store.save_call_data, call_id)

    # Handle transcript events
    elif message_type == "transcript" and call_id:
        role = message.get("role")
        transcript_type = message.get("transcriptType")
        transcript_text = message.get("transcript")

        # Only log final transcripts to avoid excessive logging
        if transcript_type == "final" and transcript_text:
            logger.info("Call %s - %s: %s", call_id, role, transcript_text)

            active_call_store.add_transcript(
                call_id=call_id,
                timestamp=timestamp,
                role=role,
                text=transcript_text,
            )

            await connection_manager.broadcast(
                {
                    "type": "transcript",
                    "call_id": call_id,
                    "role": role,
                    "text": transcript_text,
                    "timestamp": timestamp,
                }
            )

    # Handle transfer updates
    elif message_type == "transfer-update" and call_id:
        destination = message.get("destination") or {}
        dest_type = destination.get("type")

        transfer_info = None

        if dest_type == "number":
            phone = destination.get("phoneNumber")
            logger.info("Call %s transferred to number: %s", call_id, phone)
            transfer_info = {"type": "number", "phoneNumber": phone}

        elif dest_type == "assistant":
            assistant_id = destination.get("assistantId")
            logger.info("Call %s transferred to assistant: %s", call_id, assistant_id)
            transfer_info = {"type": "assistant", "assistantId": assistant_id}

        elif dest_type == "sip":
            sip_uri = destination.get("sipUri")
            logger.info("Call %s transferred to SIP: %s", call_id, sip_uri)
            transfer_info = {"type": "sip", "sipUri": sip_uri}

        if transfer_info is not None:
            active_call_store.set_transfer(
                call_id=call_id,
                timestamp=timestamp,
                transfer_info=transfer_info,
                raw_destination=destination,
            )

            await connection_manager.broadcast(
                {
                    "type": "call_transferred",
                    "call_id": call_id,
                    "destination": transfer_info,
                    "timestamp": timestamp,
                    "active_calls": active_call_store.get_summary(),
                }
            )

    # Handle end-of-call report
    elif message_type == "end-of-call-report" and call_id:
        ended_reason = message.get("endedReason")
        recording_url = message.get("recordingUrl")
        summary = message.get("summary")

        logger.info("Call %s ended: %s", call_id, ended_reason)
        logger.info("Call %s summary: %s", call_id, summary)

        active_call_store.set_end_of_call_report(
            call_id=call_id,
            summary=summary,
            recording_url=recording_url,
            ended_reason=ended_reason,
        )

    # Store all events for debugging
    if call_id:
        active_call_store.add_event(
            call_id=call_id,
            event_type=message_type or "unknown",
            timestamp=timestamp,
            data=data,
        )

    # Always return a 200 OK to acknowledge receipt
    return {"status": "ok"}


@router.get("/calls")
async def list_calls() -> Dict[str, Any]:
    """
    List active calls with details.
    """
    summary = active_call_store.get_summary()
    return {
        "active_calls": summary,
        "total": len(summary),
    }


@router.get("/calls/transferred")
async def list_transferred_calls() -> Dict[str, Any]:
    """
    List only transferred calls (call queue for human agents).
    """
    transferred = [
        {
            "call_id": call_id,
            "start_time": call_data.get("start_time"),
            "transfer_destination": call_data.get("transfer_destination"),
            "transcript_count": len(call_data.get("transcripts", [])),
        }
        for call_id, call_data in active_call_store.active_calls.items()
        if call_data.get("is_transferred", False)
    ]

    return {
        "transferred_calls": transferred,
        "total": len(transferred),
    }


@router.get("/calls/{call_id}")
async def get_call(call_id: str) -> Dict[str, Any]:
    """
    Get details for a specific call.
    """
    call = active_call_store.active_calls.get(call_id)
    if call is None:
        return {"error": "Call not found"}
    return call


