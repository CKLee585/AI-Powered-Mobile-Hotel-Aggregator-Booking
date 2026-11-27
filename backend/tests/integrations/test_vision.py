import asyncio
from dataclasses import dataclass

from google.api_core.exceptions import ServiceUnavailable

from app.services.vision import GoogleCloudVisionAdapter


@dataclass
class Annotation:
    description: str
    locations: tuple[object, ...] = ()


@dataclass
class LatLng:
    latitude: float
    longitude: float


@dataclass
class Location:
    lat_lng: LatLng


@dataclass
class WebLabel:
    label: str


@dataclass
class WebEntity:
    description: str


@dataclass
class WebPage:
    page_title: str


@dataclass
class WebDetection:
    best_guess_labels: tuple[WebLabel, ...]
    web_entities: tuple[WebEntity, ...]
    pages_with_matching_images: tuple[WebPage, ...]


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
    landmark_annotations = [
        Annotation(
            "Kuala Lumpur City Centre",
            (Location(LatLng(3.1578, 101.7120)),),
        )
    ]
    logo_annotations = [Annotation("Grand Hyatt")]
    web_detection = WebDetection(
        best_guess_labels=(WebLabel("Grand Hyatt Kuala Lumpur"),),
        web_entities=(WebEntity("Kuala Lumpur hotel"),),
        pages_with_matching_images=(
            WebPage("Grand Hyatt Kuala Lumpur - official site"),
        ),
    )


class RecordingVisionClient:
    def __init__(self):
        self.request = None
        self.timeout = None

    def annotate_image(self, *, request, timeout):
        self.request = request
        self.timeout = timeout
        return VisionResponse()


class RecoveringVisionClient(RecordingVisionClient):
    def __init__(self):
        super().__init__()
        self.call_count = 0

    def annotate_image(self, *, request, timeout):
        self.call_count += 1
        if self.call_count == 1:
            raise ServiceUnavailable("controlled temporary outage")
        return super().annotate_image(request=request, timeout=timeout)


def test_google_cloud_vision_adapter_requests_location_and_web_evidence() -> None:
    client = RecordingVisionClient()
    adapter = GoogleCloudVisionAdapter(timeout_seconds=7.5, client=client)

    evidence = asyncio.run(adapter.analyze(b"controlled-image-bytes"))

    assert client.timeout == 7.5
    assert client.request["image"].content == b"controlled-image-bytes"
    assert len(client.request["features"]) == 4
    assert evidence.text_clues == ("GRAND HYATT", "KUALA LUMPUR")
    assert evidence.landmark_clues == ("Kuala Lumpur City Centre",)
    assert evidence.logo_clues == ("Grand Hyatt",)
    assert evidence.web_clues == (
        "Grand Hyatt Kuala Lumpur",
        "Kuala Lumpur hotel",
    )
    assert evidence.matching_page_titles == (
        "Grand Hyatt Kuala Lumpur - official site",
    )
    assert evidence.landmark_locations[0].latitude == 3.1578
    assert evidence.landmark_locations[0].longitude == 101.712
    assert evidence.all_clues[:3] == [
        "GRAND HYATT",
        "KUALA LUMPUR",
        "Kuala Lumpur City Centre",
    ]


def test_google_cloud_vision_adapter_retries_a_temporary_outage_once() -> None:
    client = RecoveringVisionClient()
    adapter = GoogleCloudVisionAdapter(timeout_seconds=7.5, client=client)

    evidence = asyncio.run(adapter.analyze(b"controlled-image-bytes"))

    assert client.call_count == 2
    assert evidence.web_clues[0] == "Grand Hyatt Kuala Lumpur"
