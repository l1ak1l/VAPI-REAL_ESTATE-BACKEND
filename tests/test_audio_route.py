import io
import zipfile
from fastapi.testclient import TestClient
from main import app


class FakeRecordingService:
    def list_recent_calls(self, limit=5):
        return [{"id": f"call_{i}"} for i in range(1, limit + 1)]

    def get_call_artifacts(self, call_id: str):
        return {
            "call_id": call_id,
            "recording_raw": {"stereoUrl": f"https://fake/{call_id}"},
        }

    def get_recording_url(self, recording_obj):
        return recording_obj.get("stereoUrl")

    def fetch_recording_bytes(self, recording_url: str):
        return f"audio-bytes-for-{recording_url}".encode("utf-8")


def test_recent_recordings_route(monkeypatch):
    def fake_get_service(api_key=None):
        return FakeRecordingService()

    from routes import calls

    monkeypatch.setattr(calls, "get_vapi_service", fake_get_service)

    client = TestClient(app)
    response = client.get("/api/calls/recordings/recent?limit=2")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"

    with zipfile.ZipFile(io.BytesIO(response.content), "r") as archive:
        names = archive.namelist()
        assert len(names) == 2
        assert "recording_call_1.wav" in names
        assert archive.read("recording_call_1.wav").startswith(b"audio-bytes-for-https://fake/call_1")

