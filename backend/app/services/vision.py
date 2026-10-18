import asyncio
from dataclasses import dataclass
import re
from typing import Any, Protocol


class VisionConfigurationError(RuntimeError):
    """Raised when Cloud Vision credentials or dependencies are unavailable."""


class VisionAnalysisError(RuntimeError):
    """Raised when Google Cloud Vision cannot analyze an image."""


@dataclass(frozen=True)
class VisionEvidence:
    text_clues: tuple[str, ...] = ()
    landmark_clues: tuple[str, ...] = ()
    logo_clues: tuple[str, ...] = ()

    @property
    def all_clues(self) -> list[str]:
        values = (*self.text_clues, *self.landmark_clues, *self.logo_clues)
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
            from google.api_core.exceptions import GoogleAPICallError, RetryError
            from google.auth.exceptions import DefaultCredentialsError
            from google.cloud import vision
        except ImportError as error:
            raise VisionConfigurationError(
                "Install backend dependencies before using Google Cloud Vision."
            ) from error

        try:
            client = self._client or vision.ImageAnnotatorClient()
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
            ]
            response = client.annotate_image(
                request={"image": image, "features": features},
                timeout=self._timeout_seconds,
            )
        except DefaultCredentialsError as error:
            raise VisionConfigurationError(
                "Google Cloud Application Default Credentials are not configured."
            ) from error
        except (GoogleAPICallError, RetryError) as error:
            raise VisionAnalysisError(
                "Google Cloud Vision request failed."
            ) from error
        except Exception as error:
            raise VisionAnalysisError(
                "Google Cloud Vision could not analyze the image."
            ) from error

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
        return VisionEvidence(
            text_clues=text_clues,
            landmark_clues=landmark_clues,
            logo_clues=logo_clues,
        )
