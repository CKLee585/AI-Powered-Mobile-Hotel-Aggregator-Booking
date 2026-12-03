"""Run the O3 functional, response-time, and security/privacy evaluation."""

import argparse
import json
import re
import sqlite3
import subprocess
import sys
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
from xml.etree import ElementTree

import httpx
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.api.v1.router import get_catalog, get_place_search_adapter, get_settings
from app.core.config import Settings
from app.schemas import CandidateRequest, ImageSearchRequest, SearchQuery
from app.schemas.dashboard import PlaceDetails, PlaceReview, ReviewAuthor
from app.services import review_insights
from app.services.catalog import HotelCatalog
from app.services.provider_offers import DirectOfferSearch, OfferSearch
from app.services.provider_property_links import PropertyLinkRequest
from scripts.evaluate_candidate_ranking import evaluate
from scripts.evaluate_malaysia_100_hotels import (
    CASES_PATH, CountingGooglePlacesAdapter, pass_summary, percentile, run_pass,
)

ROOT = BACKEND_ROOT.parent
RESULTS = BACKEND_ROOT / "evaluation" / "results"
MOBILE = ROOT / "mobile_app"
API = "/api/v1"
TEXT = f"{API}/search/text"
IMAGE = f"{API}/search/image"
CANDIDATES = f"{API}/candidates"
HOTEL = f"{API}/hotels/sunway-resort"
REVIEW = f"{HOTEL}/review-insights"
DASHBOARD = f"{HOTEL}/dashboard"
OFFERS = f"{API}/provider-offers/sunway-resort/search"
PHOTO = f"{API}/hotel-photos/sunway-resort"
PLAIN = {"query": "Sunway", "limit": 3}
FILTER_TAGS = {"clean_rooms", "non_smoking"}
FILTERED = {"query": "Grand Hyatt Kuala Lumpur", "required_tags": sorted(FILTER_TAGS), "limit": 3}
OFFLINE_EVIDENCE = {
    "quote": "The room was spotless.",
    "author": "Fixture author",
    "review_id": "fixture-review-1",
}


class OfflinePlaces(CountingGooglePlacesAdapter):
    async def get_details(self, place_id):
        return PlaceDetails(
            place_id=place_id,
            name="Sunway Resort Hotel",
            address="Persiaran Lagoon, Bandar Sunway",
            reviews=[
                PlaceReview(
                    id=OFFLINE_EVIDENCE["review_id"],
                    text=OFFLINE_EVIDENCE["quote"],
                    language_code="en",
                    author=ReviewAuthor(display_name=OFFLINE_EVIDENCE["author"]),
                )
            ],
        )

    async def get_identity(self, place_id):
        return None


@contextmanager
def offline_client():
    from app.main import app

    with TemporaryDirectory(prefix="herewego-o3-") as directory:
        database = Path(directory) / "herewego.db"
        # Snapshot the SQLite fixture, including any committed WAL pages.
        source_uri = (BACKEND_ROOT / "app/data/herewego.db").as_uri() + "?mode=ro"
        with closing(sqlite3.connect(source_uri, uri=True)) as source:
            with closing(sqlite3.connect(database)) as copy:
                source.backup(copy)
        catalog = HotelCatalog(database)
        settings = Settings.model_construct(
            database_path=database,
            o2_bundle=Path(directory),
            google_hotel_place_ids={"sunway-resort": "fixture-place"},
        )
        places = OfflinePlaces()
        overrides = {
            get_settings: lambda: settings,
            get_catalog: lambda: catalog,
            get_place_search_adapter: lambda: places,
        }
        with (
            patch.object(app, "dependency_overrides", overrides),
            patch.object(review_insights, "classifier", return_value=lambda texts, **_: [
                {"label": "cleanliness/positive"} for _ in texts
            ]),
            TestClient(app, raise_server_exceptions=False) as client,
        ):
            yield client, places


def check(name, operation):
    try:
        passed, detail = operation()
    except (httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError,
            sqlite3.Error, ElementTree.ParseError) as error:
        passed, detail = False, f"Check could not complete ({type(error).__name__})."
    return {"check": name, "status": "PASS" if passed else "FAIL", "detail": detail}


def health(client):
    response = client.get("/health")
    payload = response.json()
    ok = response.status_code == 200 and payload.get("status") == "ok"
    return ok, f"HTTP {response.status_code}, status={payload.get('status')}"


def text_search(client):
    requests = [(PLAIN, "sunway-resort", 3), ({"query": "Sunwey Resor Hotel"}, "sunway-resort", 1)]
    passed, details = True, []
    for body, expected, minimum in requests:
        response = client.post(TEXT, json=body)
        rows = response.json().get("candidates", [])
        ids = [row["id"] for row in rows]
        passed &= response.status_code == 200 and minimum <= len(ids) <= 3 and ids[0] == expected
        details.append(f"{body['query']!r} HTTP {response.status_code}, ranks {ids}")
    return passed, ". ".join(details)


def filtered_search(client):
    plain = client.post(TEXT, json={"query": FILTERED["query"], "limit": 3})
    filtered = client.post(TEXT, json=FILTERED)
    unfiltered_rows = plain.json().get("candidates", [])
    rows = filtered.json().get("candidates", [])
    excluded = {row["id"] for row in unfiltered_rows if not FILTER_TAGS <= set(row["tags"])}
    ids = [row["id"] for row in rows]
    passed = (
        plain.status_code == filtered.status_code == 200
        and bool(excluded)
        and "grand-hyatt-kl" in ids
        and all(FILTER_TAGS <= set(row["tags"]) for row in rows)
        and excluded.isdisjoint(ids)
    )
    return passed, f"HTTP {plain.status_code}/{filtered.status_code}, excluded {sorted(excluded)}, kept {ids}"


def controlled_ranking():
    metrics = evaluate()["metrics"]
    passed = all(
        metrics[group]["case_count"] > 0
        and metrics[group]["top_3_hits"] == metrics[group]["case_count"]
        for group in ("text", "visual_clues")
    )
    return passed, ", ".join(
        f"{label} top-1 {row['top_1_hits']}/{row['case_count']}, "
        f"top-3 {row['top_3_hits']}/{row['case_count']}"
        for label, row in metrics.items() if label != "combined"
    )


def repeat_search(client, places):
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
    before = places.call_count
    first = pass_summary(*run_pass(client, cases, "first"))
    repeat = pass_summary(*run_pass(client, cases, "repeat"))
    fallbacks = places.call_count - before
    passed = fallbacks == 0 and all(
        row["cases"] == row["top_1_correct"] == row["local_result_count"] == 100
        for row in (first, repeat)
    )
    return passed, (
        f"Rank-1 hits {first['top_1_correct']}/{len(cases)} first and "
        f"{repeat['top_1_correct']}/{len(cases)} repeat, SQLite hits "
        f"{first['local_result_count']}/{repeat['local_result_count']}, Places fallbacks {fallbacks}"
    )


def validation_probe(client, path, body, field, error_type):
    response = client.post(path, json=body)
    errors = response.json().get("detail", []) if response.status_code == 422 else []
    ok = isinstance(errors, list) and any(
        error.get("loc") == ["body", field] and error.get("type") == error_type
        for error in errors
    )
    return ok, f"{path}/{field} HTTP {response.status_code} ({error_type if ok else 'unexpected validation'})"


def image_validation(client):
    body = {"source": "gallery", "filename": "hotel.png", "image_base64": "aGVsbG8="}
    probes = [
        validation_probe(client, IMAGE, {**body, "filename": "../../etc/passwd"}, "filename", "value_error"),
        validation_probe(client, IMAGE, {**body, "unexpected": True}, "unexpected", "extra_forbidden"),
        validation_probe(client, CANDIDATES, {"source": "gallery", "image_reference": "../../etc/passwd"},
                         "image_reference", "value_error"),
    ]
    return all(ok for ok, _ in probes), ". ".join(detail for _, detail in probes)


def dynamic_cache(client, stay):
    responses = [
        client.post(OFFERS, json=stay),
        client.get(REVIEW),
        client.get(DASHBOARD, params={key: stay[key] for key in ("checkin", "checkout", "adults", "rooms")}),
    ]
    headers = [response.headers.get("cache-control", "") for response in responses]
    codes = [response.status_code for response in responses]
    passed = codes == [200, 200, 200] and all(
        "no-store" in {token.strip().lower() for token in header.split(",")}
        for header in headers
    )
    return passed, ", ".join(
        f"{label} HTTP {code}, Cache-Control={header!r}"
        for label, code, header in zip(("offers", "review-insights", "dashboard"), codes, headers)
    )


def traceability(client, live):
    response = client.get(REVIEW)
    payload = response.json()
    status = payload.get("status")
    groups = payload.get("groups")
    if response.status_code != 200 or status != "ready" or not isinstance(groups, list) or not groups:
        return False, f"HTTP {response.status_code}, status={status}, no ready evidence groups"
    evidence = []
    valid = True
    for group in groups:
        items = group.get("evidence")
        valid &= (
            group.get("aspect") in review_insights.ASPECTS
            and group.get("polarity") in {"positive", "negative", "neutral"}
            and isinstance(items, list) and bool(items)
        )
        for item in items if isinstance(items, list) else []:
            valid &= all(isinstance(item.get(key), str) and bool(item[key].strip()) for key in OFFLINE_EVIDENCE)
            evidence.append(item)
    if not live:
        valid &= evidence == [OFFLINE_EVIDENCE]
    source = "live response fields" if live else "fixture fields matched against source"
    if not live and valid:
        valid = (
            len(groups) == 1 and groups[0]["aspect"] == "cleanliness"
            and groups[0]["polarity"] == "positive"
        )
    return valid, (
        f"HTTP 200, status={status}, {len(groups)} groups, {len(evidence)} evidence rows, "
        f"{source}, contract matched={valid}"
    )


def benchmark(client, stay, live):
    requests = [
        ("GET /health", "GET", "/health", None, 5),
        ("POST text search (plain)", "POST", TEXT, PLAIN, 5),
        ("POST text search (filtered)", "POST", TEXT, FILTERED, 5),
    ]
    if live:
        requests.extend([
            ("GET Sunway Resort photos", "GET", PHOTO, None, 2),
            ("POST Sunway Resort offers", "POST", OFFERS, stay, 2),
            ("GET Sunway Resort review insights", "GET", REVIEW, None, 2),
        ])
    results = []
    for label, method, path, body, runs in requests:
        samples, outcomes = [], []
        for _ in range(runs):
            started = perf_counter()
            try:
                response = client.request(method, path, json=body)
                outcome = response.status_code
            except httpx.RequestError as error:
                outcome = type(error).__name__
            duration = (perf_counter() - started) * 1000
            outcomes.append(outcome)
            if outcome == 200:
                samples.append(duration)
        stats = (min(samples), median(samples), percentile(samples, 95), max(samples)) if samples else (None,) * 4
        results.append({
            "request": label,
            "method": method,
            "path": path,
            "json_body": body,
            "samples_ms": [round(sample, 3) for sample in samples],
            "outcomes": outcomes,
            "status": "PASS" if len(samples) == runs else "FAIL",
            **{key: round(value, 3) if value is not None else None for key, value in zip(
                ("min_ms", "p50_ms", "p95_ms", "max_ms"), stats
            )},
        })
    return results


SECRET_PATTERNS = {
    "Google API key": r"AIza[A-Za-z0-9_-]{35}",
    "SerpApi key": r"(?i)(?:\b[\da-f]{64}\b|(?:serp[ _-]*api)[\w .-]{0,50}[:=]\s*['\"]?[\w-]{24,})",
    "OpenAI key": r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{20,}",
    "service-account material": r"""["']type["']\s*:\s*["']service_account["']|-----BEGIN (?:RSA )?PRIVATE KEY-----""",
}


def mobile_secrets():
    findings = []
    scanned = 0
    for directory in (MOBILE / "lib", MOBILE / "android"):
        if not directory.is_dir():
            return False, f"Missing source directory {directory.relative_to(ROOT)}"
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or {".gradle", "build", ".dart_tool"} & set(path.relative_to(directory).parts):
                continue
            data = path.read_bytes()
            if b"\0" in data and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
                continue
            content = data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8", errors="replace")
            scanned += 1
            findings.extend(
                f"{label} in {path.relative_to(ROOT)}" for label, pattern in SECRET_PATTERNS.items()
                if re.search(pattern, content)
            )
    ignored = subprocess.run(
        ["git", "check-ignore", "--quiet", "--", "backend/.env"], cwd=ROOT, capture_output=True,
    ).returncode == 0
    return scanned > 0 and not findings and ignored, (
        f"{scanned} mobile text files scanned, {len(findings)} credential pattern findings, "
        f"backend/.env ignored={ignored}" + (f". {', '.join(findings)}" if findings else "")
    )


def dart_source(relative):
    content = (MOBILE / "lib" / relative).read_text(encoding="utf-8")
    return re.sub(r"(?m)^\s*//.*", "", content)


def mobile_persistence():
    session = dart_source("core/session/app_session.dart")
    library = dart_source("core/storage/user_library.dart")
    keys = {"_nameKey", "_emailKey", "_onboardedKey"}
    writes = set(re.findall(r"\b(?:p|prefs)\.(?:set\w+|remove)\(\s*([^,\s)]+)", session))
    key_values = set(re.findall(r"""static const \w+Key\s*=\s*['"]([^'"]+)""", session))
    fields = re.findall(r"""['"]([A-Za-z]\w*)['"]\s*:""", library)
    session_ok = (
        writes == keys and key_values == {"session.name", "session.email", "session.onboarded"}
        and not re.search(r"password|passwd|passcode", session, re.I)
    )
    library_ok = set(fields) == {"id", "name", "address", "rating", "label", "scannedAt", "matches", "source"}
    return session_ok and library_ok, (
        f"Session key allowlist matched={session_ok}, library field allowlist matched={library_ok} "
        f"(keys {sorted(key_values)}, fields {sorted(set(fields))})"
    )


def provider_links():
    validator = dart_source("core/security/provider_url_validator.dart")
    dialog = dart_source("core/navigation/safe_external_redirection.dart")
    comparison = dart_source("features/hotel/presentation/provider_comparison.dart")
    builder = dart_source("features/hotel/domain/provider_website_links.dart")
    repository = dart_source("features/hotel/data/provider_repository.dart")
    host_map = re.search(r"trustedProviderHosts\s*=\s*<String, Set<String>>\{([^;]+)\};", validator)
    entries = re.findall(r"'([^']+)'\s*:\s*\{([^{}]+)\}", host_map[1]) if host_map else []
    hosts = {label: set(re.findall(r"'([^']+)'", values)) for label, values in entries}
    allowed = {
        "Booking.com": {"booking.com", "www.booking.com"},
        "Agoda": {"agoda.com", "www.agoda.com"},
        "Trip.com": {"trip.com", "www.trip.com"},
    }
    strict = all(guard in validator for guard in (
        "uri.scheme != 'https'", "!hosts.contains(uri.host)", "uri.userInfo.isNotEmpty",
        "uri.port != 443", "uri.authority.toLowerCase()", "throw const FormatException",
    ))
    wired = (
        "await showSafeRedirectionDialog(" in comparison
        and "validateProviderRedirectUrl(redirectUrl, providerName: providerName)" in dialog
        and "launchUrl(uri," in dialog
        and "validateProviderRedirectUrl(" in builder
        and "validateProviderRedirectUrl(" in repository
    )
    sources = [dart_source(str(path.relative_to(MOBILE / "lib")))
               for path in (MOBILE / "lib/features/hotel").rglob("*.dart")]
    bypass = any(re.search(r"\blaunchUrl(?:String)?\s*\(|trivago", source, re.I) for source in sources)
    exact_hosts = len(entries) == len(allowed) and hosts == allowed
    return strict and wired and exact_hosts and not bypass, (
        f"Exact provider allowlist matched={exact_hosts}, hosts {sorted(set().union(*hosts.values()))}, "
        f"HTTPS and exact-host guards={strict}, "
        f"validated redirect wiring={wired}, direct launcher or Trivago references={bypass}"
    )


def mobile_platform():
    android = "{http://schemas.android.com/apk/res/android}"
    manifest = ElementTree.parse(MOBILE / "android/app/src/main/AndroidManifest.xml").getroot()
    queries = set()
    query_nodes = manifest.findall("queries")
    for query in query_nodes:
        for child in query:
            queries.add((child.tag, tuple(sorted(child.attrib.items())), tuple(sorted(
                (node.tag, tuple(sorted(node.attrib.items()))) for node in child
            ))))
    expected = {
        ("package", ((android + "name", "com.google.android.googlequicksearchbox"),), ()),
        ("intent", (), (
            ("action", ((android + "name", "android.intent.action.VIEW"),)),
            ("category", ((android + "name", "android.intent.category.BROWSABLE"),)),
            ("data", ((android + "scheme", "https"),)),
        )),
        ("intent", (), (
            ("action", ((android + "name", "android.intent.action.PROCESS_TEXT"),)),
            ("data", ((android + "mimeType", "text/plain"),)),
        )),
    }
    broad = any(
        node.get(android + "name") == "android.permission.QUERY_ALL_PACKAGES"
        for node in manifest if node.tag.startswith("uses-permission")
    )
    spec = (MOBILE / "pubspec.yaml").read_text(encoding="utf-8")
    spec = re.sub(r"(?m)#.*$", "", spec)
    sdk_pattern = r"[\w-]*(?:stripe|razorpay|paypal|braintree|checkout|in_app_purchase|paystack|square_payment|adyen|flutterwave)[\w-]*"
    payment = sorted(set(re.findall(rf"""(?im)['"]?\b({sdk_pattern})['"]?\s*:""", spec)))
    scoped = len(query_nodes) == 1 and queries == expected and not broad
    return scoped and not payment, f"Scoped Android queries={scoped}, payment SDK declarations={payment}"


def api_boundary(client, image, cache):
    models = (SearchQuery, ImageSearchRequest, CandidateRequest, OfferSearch, DirectOfferSearch, PropertyLinkRequest)
    strict = all(model.model_config.get("extra") == "forbid" for model in models)
    text_ok, text_detail = validation_probe(client, TEXT, {**PLAIN, "unexpected": True}, "unexpected", "extra_forbidden")
    return strict and text_ok and image["status"] == cache["status"] == "PASS", (
        f"{len(models)} request schemas checked for extra=forbid, all strict={strict}. {text_detail}. "
        f"Image path and schema validation {image['status']}, dynamic no-store {cache['status']}"
    )


def evaluate_target(client, local_client, places, *, live_url):
    checkin = date.today() + timedelta(days=14)
    stay = {
        "checkin": checkin.isoformat(),
        "checkout": (checkin + timedelta(days=2)).isoformat(),
        "adults": 2,
        "rooms": 1,
    }
    live = live_url is not None
    functional = [
        check("Health endpoint", lambda: health(client)),
        check("Text search and typo tolerance", lambda: text_search(client)),
        check("Stay-quality filter enforcement", lambda: filtered_search(client)),
        check("Week 4 controlled candidate ranking", controlled_ranking),
        check("Malaysia 100-hotel repeat search (in-process)", lambda: repeat_search(local_client, places)),
        check("Image input validation", lambda: image_validation(client)),
        check("Dynamic endpoint cache control", lambda: dynamic_cache(client, stay)),
        check("Review insights traceability", lambda: traceability(client, live)),
    ]
    latency = benchmark(client, stay, live)
    security = [
        check("MASVS-STORAGE-1", mobile_secrets),
        check("MASVS-STORAGE-2", mobile_persistence),
        check("MASVS-NETWORK-1", provider_links),
        check("MASVS-PLATFORM-1", mobile_platform),
        check("MASVS-API-BOUNDARY", lambda: api_boundary(client, functional[5], functional[6])),
    ]
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "live" if live else "in-process",
        "passed": all(row["status"] == "PASS" for row in [*functional, *latency, *security]),
        "functional": functional,
        "latency": latency,
        "security_privacy": security,
    }


def markdown(report):
    lines = [
        "# O3 technical evaluation", "",
        f"Mode **{report['mode']}** · {'PASS' if report['passed'] else 'FAIL'} · {report['generated_at_utc']}", "",
        "The Week 4 ranking and SQLite repeat checks use local fixtures in either mode.",
    ]
    if report["mode"] == "in-process":
        lines.append("The TestClient run uses a SQLite snapshot, stubbed source reviews and classifier, and disabled provider credentials.")
    for section, heading in (
        ("functional", "Functional verification matrix"),
        ("latency", "Response-time latency benchmark"),
        ("security_privacy", "OWASP MASVS security and privacy checks"),
    ):
        lines.extend(["", f"## {heading}", ""])
        if section == "latency":
            lines.extend([
                "Times cover successful HTTP 200 responses. p50 is the median and p95 uses nearest rank. "
                "Requests run serially with no warm-up. The live run can include service and provider caches. "
                "PASS requires all requests to return HTTP 200. The benchmark records latency without a time threshold.", "",
                "| Request | Result | HTTP outcomes | Min ms | p50 ms | p95 ms | Max ms |",
                "| --- | --- | --- | ---: | ---: | ---: | ---: |",
            ])
            for row in report[section]:
                values = [row["request"], row["status"], ", ".join(map(str, row["outcomes"]))]
                values.extend(f"{row[key]:.3f}" if row[key] is not None else "—"
                              for key in ("min_ms", "p50_ms", "p95_ms", "max_ms"))
                lines.append("| " + " | ".join(values) + " |")
        else:
            if section == "security_privacy":
                lines.extend([
                    "These project-specific checks cover selected source and API controls. "
                    "MASVS-API-BOUNDARY is a project label. Full MASVS conformance requires broader verification. "
                    "[OWASP MASVS control guidance](https://mas.owasp.org/MASVS/03-Using_the_MASVS/).", "",
                ])
            lines.extend(["| Check | Result | Measured detail |", "| --- | --- | --- |"])
            for row in report[section]:
                detail = row["detail"].replace("|", r"\|").replace("\n", " ")
                lines.append(f"| {row['check']} | {row['status']} | {detail} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-url", help="Base URL of a running backend.")
    parser.add_argument("--output-dir", type=Path, default=RESULTS)
    args = parser.parse_args()
    if args.live_url:
        url = httpx.URL(args.live_url)
        if url.scheme not in {"http", "https"} or not url.host:
            parser.error("--live-url requires an absolute HTTP(S) URL.")
    with offline_client() as (local, places):
        if args.live_url:
            with httpx.Client(base_url=args.live_url, timeout=45, follow_redirects=False) as client:
                report = evaluate_target(client, local, places, live_url=args.live_url)
        else:
            report = evaluate_target(local, local, places, live_url=None)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "o3_technical_evaluation.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    (args.output_dir / "O3_TECHNICAL_EVALUATION_REPORT.md").write_text(
        markdown(report), encoding="utf-8"
    )
    print(f"O3 technical evaluation {'PASS' if report['passed'] else 'FAIL'}. Reports in {args.output_dir}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
