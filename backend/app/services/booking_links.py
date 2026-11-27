"""Build external OTA links without credentials or reservation creation."""

import re
from datetime import date, datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

PROVIDER_HOSTS = {
    "booking": frozenset({"booking.com", "www.booking.com"}),
    "agoda": frozenset({"agoda.com", "www.agoda.com"}),
    "trip": frozenset({"trip.com", "www.trip.com"}),
}
PROVIDER_NAMES = {"booking": "Booking.com", "agoda": "Agoda", "trip": "Trip.com"}


def trusted_provider_url(url: str, provider: str) -> str:
    """Exact hosts only, shared contract with the Android redirect validator."""
    if provider not in PROVIDER_HOSTS:
        raise ValueError("Unknown booking provider.")
    if not isinstance(url, str) or re.search(r"[\x00-\x20\x7f\\]", url):
        raise ValueError("Provider links must not contain whitespace or backslashes.")
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname not in PROVIDER_HOSTS[provider]
        or parts.username is not None
        or parts.password is not None
        or parts.port not in (None, 443)
        or parts.netloc.lower()
        not in {
            host + port for host in PROVIDER_HOSTS[provider] for port in ("", ":443")
        }
    ):
        raise ValueError("Only the selected provider's trusted HTTPS host is allowed.")
    return url


def canonical_provider_url(url: str, provider: str) -> str:
    """Normalize a known Trip locale without allowing regional hosts in the app."""
    if isinstance(url, str) and not re.search(r"[\x00-\x20\x7f\\]", url):
        parts = urlsplit(url)
        if (
            provider == "trip"
            and parts.scheme == "https"
            and parts.netloc
            in {
                "mx.trip.com",
                "my.trip.com",
                "uk.trip.com",
                "us.trip.com",
                "hk.trip.com",
                "sg.trip.com",
            }
            and parts.path.startswith("/hotels/")
        ):
            url = urlunsplit(parts._replace(netloc="www.trip.com"))
    return trusted_provider_url(url, provider)


def resolve_stay_dates(
    checkin: str | None = None, checkout: str | None = None
) -> tuple[date, date]:
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date()

    def parse(value: str) -> date:
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Stay dates must use YYYY-MM-DD.")
        return date.fromisoformat(value)

    start = parse(checkin) if checkin is not None else today + timedelta(days=1)
    end = parse(checkout) if checkout is not None else start + timedelta(days=1)
    if not today <= start < end <= today + timedelta(days=500):
        raise ValueError("Choose future stay dates within 500 days.")
    if (end - start).days > 90:
        raise ValueError("Choose a stay of up to 90 nights.")
    return start, end


def build_booking_links(
    hotel_name: str,
    address: str,
    checkin: str | None = None,
    checkout: str | None = None,
    adults: int = 2,
    rooms: int = 1,
    direct_property_urls: dict[str, str] | None = None,
) -> dict[str, str]:
    """Return booking/agoda/trip links. Search fallbacks require hotel confirmation.

    Direct URL keys may be short IDs or display names (e.g. Booking.com).
    Checkout defaults to one night after the resolved check-in date.
    """
    if not isinstance(hotel_name, str) or not hotel_name.strip():
        raise ValueError("Provide a non-empty hotel name.")
    if not isinstance(address, str):
        raise ValueError("The address must be a string.")
    if (
        type(adults) is not int
        or type(rooms) is not int
        or not 1 <= rooms <= adults <= 30
    ):
        raise ValueError("Choose 1 to 30 adults and at least one adult per room.")
    start, end = resolve_stay_dates(checkin, checkout)
    query = ", ".join(part.strip() for part in (hotel_name, address) if part.strip())
    bases = {
        "booking": ("https://www.booking.com/searchresults.html", "ss"),
        "agoda": ("https://www.agoda.com/search", "textToSearch"),
        "trip": ("https://www.trip.com/hotels/list", "keyword"),
    }
    keys = {
        "booking": ("checkin", "checkout", "group_adults", "no_rooms"),
        "agoda": ("checkIn", "checkOut", "adults", "rooms"),
        "trip": ("checkin", "checkout", "adult", "crn"),
    }
    direct = {}
    for key, value in (direct_property_urls or {}).items():
        normalized = key.casefold().removesuffix(".com")
        if normalized not in bases:
            raise ValueError("Unknown booking provider.")
        direct[normalized] = trusted_provider_url(value, normalized)
    results = {}
    for provider, (base, query_key) in bases.items():
        parts = urlsplit(direct.get(provider, base))
        params = dict(
            zip(keys[provider], (start.isoformat(), end.isoformat(), adults, rooms))
        )
        if provider == "agoda":
            params["los"] = (end - start).days
        if provider not in direct:
            params[query_key] = query
        # Replace all duplicates, including differently cased old stay fields.
        replaced = {key.casefold() for key in params}
        previous = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.casefold() not in replaced
        ]
        results[provider] = urlunsplit(
            parts._replace(query=urlencode(previous + list(params.items())))
        )
    return results
