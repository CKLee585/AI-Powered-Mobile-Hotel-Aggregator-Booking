import asyncio
from dataclasses import dataclass
import re
import time
from typing import Any, Protocol


class VisionConfigurationError(RuntimeError):
    """Raised when Cloud Vision credentials or dependencies are unavailable."""


class VisionAnalysisError(RuntimeError):
    """Raised when Google Cloud Vision cannot analyze an image."""


@dataclass(frozen=True)
class VisionLandmarkLocation:
    description: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class VisionEvidence:
    text_clues: tuple[str, ...] = ()
    landmark_clues: tuple[str, ...] = ()
    logo_clues: tuple[str, ...] = ()
    web_clues: tuple[str, ...] = ()
    matching_page_titles: tuple[str, ...] = ()
    landmark_locations: tuple[VisionLandmarkLocation, ...] = ()

    @property
    def all_clues(self) -> list[str]:
        values = (
            *self.text_clues,
            *self.landmark_clues,
            *self.logo_clues,
            *self.web_clues,
            *self.matching_page_titles,
        )
        clues: list[str] = []
        seen: set[str] = set()
        for value in values:
            clue = re.sub(r"\s+", " ", value).strip()
            key = clue.casefold()
            if len(clue) >= 2 and key not in seen:
                clues.append(clue)
                seen.add(key)
        return clues[:30]


class CloudVisionAdapter(Protocol):
    source_name: str

    async def analyze(self, image_bytes: bytes) -> VisionEvidence: ...


class GoogleCloudVisionAdapter:
    source_name = "google_cloud_vision"

    def __init__(self, *, timeout_seconds: float = 15.0, client: Any = None):
        self._timeout_seconds = timeout_seconds
        self._client = client

    async def analyze(self, image_bytes: bytes) -> VisionEvidence:
        return await asyncio.to_thread(self._analyze_sync, image_bytes)

    def _analyze_sync(self, image_bytes: bytes) -> VisionEvidence:
        try:
            from google.api_core import exceptions as api_exceptions
            from google.auth.exceptions import DefaultCredentialsError, RefreshError
            from google.cloud import vision
        except ImportError as error:
            raise VisionConfigurationError(
                "Install backend dependencies before using Google Cloud Vision."
            ) from error

        image = vision.Image(content=image_bytes)
        features = [
            vision.Feature(type_=vision.Feature.Type.TEXT_DETECTION),
            vision.Feature(
                type_=vision.Feature.Type.LANDMARK_DETECTION,
                max_results=5,
            ),
            vision.Feature(
                type_=vision.Feature.Type.LOGO_DETECTION,
                max_results=5,
            ),
            vision.Feature(
                type_=vision.Feature.Type.WEB_DETECTION,
                max_results=10,
            ),
        ]
        response = None
        for attempt in range(2):
            try:
                client = self._client or vision.ImageAnnotatorClient()
                response = client.annotate_image(
                    request={"image": image, "features": features},
                    timeout=self._timeout_seconds,
                )
                break
            except DefaultCredentialsError as error:
                raise VisionConfigurationError(
                    "Google Cloud Vision authentication is not configured. "
                    "Run 'gcloud auth application-default login' on the backend computer."
                ) from error
            except RefreshError as error:
                if attempt == 0:
                    time.sleep(0.25)
                    continue
                raise VisionConfigurationError(
                    "Google Cloud Vision authentication expired and could not be "
                    "refreshed. Run 'gcloud auth application-default login' on "
                    "the backend computer."
                ) from error
            except api_exceptions.Unauthenticated as error:
                if attempt == 0:
                    time.sleep(0.25)
                    continue
                raise VisionConfigurationError(
                    "Google Cloud Vision rejected the refreshed authentication. "
                    "Run 'gcloud auth application-default login' on the backend computer."
                ) from error
            except api_exceptions.Forbidden as error:
                raise VisionConfigurationError(
                    "Google Cloud Vision access is denied. Confirm that the Vision "
                    "API is enabled and the backend account has permission."
                ) from error
            except (
                api_exceptions.DeadlineExceeded,
                api_exceptions.GatewayTimeout,
                api_exceptions.ServiceUnavailable,
                api_exceptions.TooManyRequests,
            ) as error:
                if attempt == 0:
                    time.sleep(0.25)
                    continue
                raise VisionAnalysisError(
                    "Google Cloud Vision is temporarily unavailable after retrying."
                ) from error
            except api_exceptions.GoogleAPICallError as error:
                raise VisionAnalysisError(
                    "Google Cloud Vision request failed."
                ) from error
            except Exception as error:
                raise VisionAnalysisError(
                    "Google Cloud Vision could not analyze the image."
                ) from error

        if response is None:
            raise VisionAnalysisError(
                "Google Cloud Vision did not return a response."
            )

        if response.error.message:
            raise VisionAnalysisError(response.error.message)

        full_text = getattr(response.full_text_annotation, "text", "") or ""
        text_clues = tuple(
            line.strip()
            for line in full_text.splitlines()
            if len(line.strip()) >= 2
        )
        if not text_clues:
            text_clues = tuple(
                annotation.description.strip()
                for annotation in response.text_annotations[:12]
                if len(annotation.description.strip()) >= 2
            )

        landmark_clues = tuple(
            annotation.description.strip()
            for annotation in response.landmark_annotations
            if len(annotation.description.strip()) >= 2
        )
        logo_clues = tuple(
            annotation.description.strip()
            for annotation in response.logo_annotations
            if len(annotation.description.strip()) >= 2
        )
        landmark_locations: list[VisionLandmarkLocation] = []
        for annotation in response.landmark_annotations:
            description = annotation.description.strip()
            for location in getattr(annotation, "locations", ())[:1]:
                point = getattr(location, "lat_lng", None)
                latitude = getattr(point, "latitude", None)
                longitude = getattr(point, "longitude", None)
                if isinstance(latitude, (int, float)) and isinstance(
                    longitude, (int, float)
                ):
                    landmark_locations.append(
                        VisionLandmarkLocation(
                            description=description,
                            latitude=float(latitude),
                            longitude=float(longitude),
                        )
                    )

        web_detection = getattr(response, "web_detection", None)
        best_guess_labels = tuple(
            label.label.strip()
            for label in getattr(web_detection, "best_guess_labels", ())[:5]
            if len(label.label.strip()) >= 2
        )
        web_entities = tuple(
            entity.description.strip()
            for entity in getattr(web_detection, "web_entities", ())[:10]
            if len(entity.description.strip()) >= 2
        )
        web_clues = _unique_clues((*best_guess_labels, *web_entities), limit=12)
        matching_page_titles = _unique_clues(
            (
                page.page_title.strip()
                for page in getattr(
                    web_detection,
                    "pages_with_matching_images",
                    (),
                )[:5]
                if len(page.page_title.strip()) >= 2
            ),
            limit=5,
        )
        return VisionEvidence(
            text_clues=text_clues,
            landmark_clues=landmark_clues,
            logo_clues=logo_clues,
            web_clues=web_clues,
            matching_page_titles=matching_page_titles,
            landmark_locations=tuple(landmark_locations),
        )


def _unique_clues(values: Any, *, limit: int) -> tuple[str, ...]:
    clues: list[str] = []
    seen: set[str] = set()
    for raw_value in values:
        value = re.sub(r"\s+", " ", str(raw_value)).strip()
        key = value.casefold()
        if len(value) < 2 or key in seen:
            continue
        clues.append(value[:240])
        seen.add(key)
        if len(clues) == limit:
            break
    return tuple(clues)
