from fastapi.testclient import TestClient
from main import app


class FakeTranscriptService:
    def list_recent_calls(self, limit=5):
        return [{"id": f"call_{i}"} for i in range(1, limit + 1)]

    def get_call_artifacts(self, call_id: str):
        return {
            "call_id": call_id,
            "transcript": f"Transcript content for {call_id}",
        }


def test_recent_transcripts_route(monkeypatch):
    def fake_get_service(api_key=None):
        return FakeTranscriptService()

    from routes import calls

    monkeypatch.setattr(calls, "get_vapi_service", fake_get_service)

    client = TestClient(app)
    response = client.get("/api/calls/transcripts/recent?limit=3")

    assert response.status_code == 200
    body = response.json()

    assert body["count"] == 3
    assert len(body["transcripts"]) == 3
    assert body["transcripts"][0]["transcript"] == "Transcript content for call_1"

