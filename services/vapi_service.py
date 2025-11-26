import requests
import os
import json
from typing import Optional, Dict, Any, List


def extract_recording_url(recording_obj: Any) -> Optional[str]:
    """
    Extracts the best available recording URL from Vapi's recording artifact.
    Supports: stereo, mono combined, or any string URL fallback.
    """
    if not recording_obj:
        return None

    # If Vapi returns a dict
    if isinstance(recording_obj, dict):
        # Prefer stereo
        if "stereoUrl" in recording_obj:
            return recording_obj["stereoUrl"]

        # Fallback to mono combined
        if "mono" in recording_obj and isinstance(recording_obj["mono"], dict):
            if "combinedUrl" in recording_obj["mono"]:
                return recording_obj["mono"]["combinedUrl"]

        # Fallback: find any string URL inside the dict
        for _, val in recording_obj.items():
            if isinstance(val, str) and val.startswith("http"):
                return val

    # If it's already a string
    if isinstance(recording_obj, str):
        return recording_obj

    return None


class VapiService:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get('VAPI_API_KEY')
        if not self.api_key:
            raise ValueError("API key not provided and VAPI_API_KEY environment variable not set")
        self.base_url = "https://api.vapi.ai"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    def get_call_artifacts(self, call_id: str) -> Dict[str, Any]:
        """
        Retrieve call transcripts and logs from Vapi API
        """
        url = f"{self.base_url}/call/{call_id}"
        response = requests.get(url, headers=self.headers)

        if response.status_code != 200:
            raise Exception(f"API request failed with status code {response.status_code}: {response.text}")

        call_data = response.json()
        artifacts = call_data.get('artifact', {})

        return {
            'call_id': call_id,
            'transcript': artifacts.get('transcript'),
            'recording_raw': artifacts.get('recording'),
            'log_url': artifacts.get('logUrl'),
            'pcap_url': artifacts.get('pcapUrl'),
            'messages': artifacts.get('messages'),
            'nodes': artifacts.get('nodes'),
            'full_artifacts': artifacts
        }

    def list_recent_calls(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        List recent calls from Vapi API
        """
        url = f"{self.base_url}/call?limit={limit}"
        response = requests.get(url, headers=self.headers)

        if response.status_code != 200:
            raise Exception(f"API request failed with status code {response.status_code}: {response.text}")

        return response.json()

    def download_recording(self, recording_url: str, output_path: str) -> str:
        """
        Download a recording from Vapi
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }

        response = requests.get(recording_url, headers=headers, stream=True)

        if response.status_code != 200:
            raise Exception(f"Download failed with status code {response.status_code}: {response.text}")

        with open(output_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)

        return output_path

    def fetch_recording_bytes(self, recording_url: str) -> bytes:
        """
        Fetch recording bytes without persisting to disk.
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }

        response = requests.get(recording_url, headers=headers, stream=True)

        if response.status_code != 200:
            raise Exception(f"Download failed with status code {response.status_code}: {response.text}")

        return response.content

    def save_transcript_to_file(self, transcript: Any, output_path: str) -> str:
        """
        Save transcript to a file
        """
        with open(output_path, 'w') as f:
            if isinstance(transcript, str):
                f.write(transcript)
            elif isinstance(transcript, list):
                for line in transcript:
                    f.write(line + "\n")
            else:
                f.write("Unknown transcript format:\n")
                f.write(json.dumps(transcript, indent=2))

        return output_path

    def get_recording_url(self, recording_obj: Any) -> Optional[str]:
        """
        Extract recording URL from recording object
        """
        return extract_recording_url(recording_obj)