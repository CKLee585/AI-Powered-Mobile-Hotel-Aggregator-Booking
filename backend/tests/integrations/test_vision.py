import asyncio
from dataclasses import dataclass

from app.services.vision import GoogleCloudVisionAdapter


@dataclass
class Annotation:
    description: str


@dataclass
class FullTextAnnotation:
    text: str


@dataclass
class ErrorStatus:
    message: str = ""


class VisionResponse:
    error = ErrorStatus()
    full_text_annotation = FullTextAnnotation(
        text="GRAND HYATT\nKUALA LUMPUR"
    )
    text_annotations = []
    landmark_annotations = [Annotation("Kuala Lumpur City Centre")]
    logo_annotations = [Annotation("Grand Hyatt")]


class RecordingVisionClient:
    def __init__(self):
        self.request = None
        self.timeout = None

    def annotate_image(self, *, request, timeout):
        self.request = request
        self.timeout = timeout
        return VisionResponse()


def test_google_cloud_vision_adapter_requests_three_evidence_types() -> None:
    client = RecordingVisionClient()
    adapter = GoogleCloudVisionAdapter(timeout_seconds=7.5, client=client)

    evidence = asyncio.run(adapter.analyze(b"controlled-image-bytes"))

    assert client.timeout == 7.5
    assert client.request["image"].content == b"controlled-image-bytes"
    assert len(client.request["features"]) == 3
    assert evidence.text_clues == ("GRAND HYATT", "KUALA LUMPUR")
    assert evidence.landmark_clues == ("Kuala Lumpur City Centre",)
    assert evidence.logo_clues == ("Grand Hyatt",)
    assert evidence.all_clues == [
        "GRAND HYATT",
        "KUALA LUMPUR",
        "Kuala Lumpur City Centre",
    ]
