import json
import subprocess
import sys

from scripts.run_o3_evaluation import BACKEND_ROOT


def test_o3_evaluation_in_process(tmp_path):
    completed = subprocess.run(
        [sys.executable, str(BACKEND_ROOT / "scripts/run_o3_evaluation.py"),
         "--output-dir", str(tmp_path)],
        cwd=BACKEND_ROOT,
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    report = json.loads((tmp_path / "o3_technical_evaluation.json").read_text())
    assert report["mode"] == "in-process"
    assert report["passed"] is True
    assert len(report["functional"]) == 8
    assert all(row["status"] == "PASS" and row["detail"] for row in report["functional"])
    assert {"MASVS-STORAGE-1", "MASVS-STORAGE-2", "MASVS-NETWORK-1",
            "MASVS-PLATFORM-1", "MASVS-API-BOUNDARY"} == {
        row["check"] for row in report["security_privacy"] if row["status"] == "PASS"
    }
    assert len(report["latency"]) == 3
    for series in report["latency"]:
        assert series["status"] == "PASS"
        assert series["outcomes"] == [200] * 5
        assert len(series["samples_ms"]) == 5
        assert 0 <= series["min_ms"] <= series["p50_ms"] <= series["p95_ms"] <= series["max_ms"]
    markdown = (tmp_path / "O3_TECHNICAL_EVALUATION_REPORT.md").read_text()
    for heading in (
        "Functional verification matrix",
        "Response-time latency benchmark",
        "OWASP MASVS security and privacy checks",
    ):
        assert f"## {heading}" in markdown
