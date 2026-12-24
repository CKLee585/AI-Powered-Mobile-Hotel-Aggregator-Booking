import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if cleaned == "guest@local" or cleaned.endswith("@guest.local"):
        raise ValueError("Reserved guest address cannot be used.")
    if not EMAIL_PATTERN.fullmatch(cleaned) or len(cleaned) > 160:
        raise ValueError("Enter a valid email address.")
    return cleaned


class SignUpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=80)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Enter your name.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email(value)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email(value)


class GuestSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    guest_key: str | None = Field(default=None, min_length=16, max_length=128)

    @field_validator("guest_key")
    @classmethod
    def validate_guest_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 16:
            raise ValueError("Invalid guest key.")
        return cleaned


class UserProfileResponse(BaseModel):
    id: int
    name: str
    email: str
    is_guest: bool = False


class AuthSessionResponse(BaseModel):
    user: UserProfileResponse
    token: str
    guest_key: str | None = None


class LibraryHotelPayload(BaseModel):
    """Only hotel identity fields are persisted; volatile prices are never stored."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=200)
    address: str = Field(..., min_length=1, max_length=300)
    rating: float = Field(default=0.0, ge=0.0, le=5.0)

    @field_validator("id", "name", "address")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class ScanRecordPayload(BaseModel):
    """Metadata for a camera or gallery scan; raw photos are never persisted."""

    model_config = ConfigDict(extra="forbid")

    id: str | None = Field(default=None, max_length=128)
    label: str = Field(..., min_length=1, max_length=200)
    scannedAt: str = Field(..., min_length=10, max_length=64)
    matches: int = Field(..., ge=0, le=100)
    source: Literal["camera", "gallery"] = "camera"

    @field_validator("label", "scannedAt")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("id")
    @classmethod
    def strip_optional_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class UserLibraryResponse(BaseModel):
    saved: list[LibraryHotelPayload]
    recent: list[LibraryHotelPayload]
    scans: list[ScanRecordPayload]
