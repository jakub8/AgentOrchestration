import json
import subprocess
import sys

import pytest

from tools.validate_image_promotion import validate_promotion


VALID_DIGEST = "ghcr.io/acme/app@sha256:" + "a" * 64


def test_validate_promotion_accepts_matching_approved_digest():
    report = {"status": "approved", "digest": VALID_DIGEST}

    assert validate_promotion(VALID_DIGEST, report) == VALID_DIGEST


def test_validate_promotion_rejects_mutable_tag():
    report = {"status": "approved", "digest": VALID_DIGEST}

    with pytest.raises(ValueError, match="immutable sha256 digest"):
        validate_promotion("ghcr.io/acme/app:latest", report)


def test_validate_promotion_rejects_missing_or_mismatched_scan_approval():
    with pytest.raises(ValueError, match="does not approve"):
        validate_promotion(VALID_DIGEST, {"status": "failed", "digest": VALID_DIGEST})

    with pytest.raises(ValueError, match="does not match"):
        validate_promotion(
            VALID_DIGEST,
            {"status": "approved", "digest": "ghcr.io/acme/app@sha256:" + "b" * 64},
        )


def test_cli_denies_promotion_without_matching_scan_report(tmp_path):
    report_path = tmp_path / "scan.json"
    report_path.write_text(json.dumps({"status": "approved", "digest": VALID_DIGEST}))

    denied = subprocess.run(
        [
            sys.executable,
            "tools/validate_image_promotion.py",
            "--digest",
            "ghcr.io/acme/app@sha256:" + "c" * 64,
            "--scan-report",
            str(report_path),
        ],
        text=True,
        capture_output=True,
    )

    assert denied.returncode == 1
    assert "does not match scan approval" in denied.stderr


def test_publish_workflow_signs_only_after_scan_gate():
    workflow = open(".github/workflows/publish-image.yml", encoding="utf-8").read()
    sign_job = workflow.split("  sign-image:", 1)[1].split("  promote-image:", 1)[0]

    assert "needs:" in sign_job
    assert "- scan-image" in sign_job
    assert "tools/validate_image_promotion.py" in sign_job
    assert "cosign sign --yes \"${approved}\"" in sign_job
    assert "${IMAGE_NAME}@${{ needs.build-image.outputs.image-digest }}" in sign_job
    assert "cosign sign --yes \"${IMAGE_NAME}:" not in sign_job
