"""Check Interview and Screen requests against mocked HTTP endpoints."""

import json
from pathlib import Path

import pytest
import respx
from click.testing import CliRunner

from coderpad_cli import main
from tests.json_support import json_object

_USAGE_ERROR = 2
_QUESTION_ID = 42
_INTERVIEW = "https://app.coderpad.io/api"
_SCREEN = "https://screen.coderpad.io/assessment/api/v1.1"
_EU = "https://www.codingame.eu/assessment/api/v1.1"
_PAD = ("pads", "update", "demo", "--question-id", "42")
_CREATE = ("screen", "campaigns", "create")
_LOGO = ("screen", "upload-logo")
_OFFLINE = {"CODERPAD_SCREEN_API_KEY": "", "CODERPAD_API_KEY": ""}


def test_quota() -> None:
    """Keep null dates and exhausted limits distinct."""
    quota = {
        "trial_expires_at": None,
        "quota_reset_at": None,
        "pads_used": 10,
        "pads_remaining": 0,
        "billing_cycle_pad_limit": 10,
        "unlimited": False,
        "overages_enabled": False,
    }
    with respx.mock() as router:
        _ = router.get(url=f"{_INTERVIEW}/quota").respond(json=quota)
        result = CliRunner().invoke(
            cli=main,
            args=["quota", "get"],
            env={"CODERPAD_API_KEY": "synthetic"},
        )
    assert result.exit_code == 0
    assert json_object(data=result.stdout) == quota


def test_switch() -> None:
    """Require confirmation before switching to a bank question."""
    runner = CliRunner()
    with respx.mock() as router:
        preview = runner.invoke(
            cli=main, args=[*_PAD, "--dry-run"], env=_OFFLINE
        )
        assert json_object(data=preview.stdout)["question_id"] == _QUESTION_ID
        assert (
            runner.invoke(cli=main, args=_PAD, env=_OFFLINE).exit_code
            == _USAGE_ERROR
        )
        invalid = runner.invoke(
            cli=main,
            args=[
                "pads",
                "update",
                "../bad",
                "--question-id",
                "42",
                "--dry-run",
            ],
        )
        assert invalid.exit_code == _USAGE_ERROR
        route = router.put(url=f"{_INTERVIEW}/pads/demo").respond(
            json={"status": "OK"}
        )
        result = runner.invoke(
            cli=main,
            args=[*_PAD, "--yes"],
            env={"CODERPAD_API_KEY": "synthetic"},
        )
    assert result.exit_code == 0
    assert route.calls.last.request.content == b"question_id=42"


def test_create_campaign(*, tmp_path: Path) -> None:
    """Match the offline preview and preserve ordered nested
    selections.
    """
    campaign = {
        "name": "Engineering",
        "team_id": "team",
        "product": "SCREEN",
        "settings": {"copy_paste_blocked": False},
        "communication": {"subject": "Welcome"},
        "questions": [
            {
                "type": "QUESTION",
                "question_id": "first",
                "blocks": [{"type": "QUESTION", "question_id": "second"}],
            },
            {
                "type": "RANDOM_QUESTION_SET",
                "configuration": {"domain_id": 42},
            },
        ],
    }
    path = tmp_path / "campaign.json"
    _ = path.write_text(data=json.dumps(obj=campaign), encoding="utf-8")
    args = [*_CREATE, str(object=path), "--region", "eu"]
    runner = CliRunner()
    with respx.mock() as router:
        preview = runner.invoke(
            cli=main, args=[*args, "--dry-run"], env=_OFFLINE
        )
        assert json_object(data=preview.stdout)["body"] == campaign
        route = router.post(url=f"{_EU}/campaigns").respond(json={"id": 121})
        result = runner.invoke(
            cli=main, args=args, env={"CODERPAD_SCREEN_API_KEY": "screen"}
        )
    assert json_object(data=result.stdout) == {"id": 121}
    assert route.call_count == 1
    assert route.calls.last.request.headers["API-Key"] == "screen"
    assert json.loads(s=route.calls.last.request.content) == campaign


@pytest.mark.parametrize(
    argnames="data", argvalues=["secret", '{"name":"secret","questions":[]}']
)
def test_bad_campaign(*, tmp_path: Path, data: str) -> None:
    """Reject invalid definitions locally without echoing their values."""
    path = tmp_path / "invalid.json"
    _ = path.write_text(data=data, encoding="utf-8")
    result = CliRunner().invoke(
        cli=main, args=[*_CREATE, str(object=path)], env=_OFFLINE
    )
    assert result.exit_code == _USAGE_ERROR
    assert "Invalid campaign" in result.stderr
    assert "secret" not in result.stderr


@pytest.mark.parametrize(
    argnames=("content", "media_type"),
    argvalues=[
        (b"GIF89a", "image/gif"),
        (b"\xff\xd8\xff", "image/jpeg"),
        (b"\x89PNG\r\n\x1a\n", "image/png"),
    ],
)
def test_logo(*, tmp_path: Path, content: bytes, media_type: str) -> None:
    """Send raw bytes with the detected media type."""
    path = tmp_path / "logo"
    _ = path.write_bytes(data=content)
    args = [*_LOGO, str(object=path)]
    runner = CliRunner()
    with respx.mock() as router:
        preview = runner.invoke(
            cli=main, args=[*args, "--dry-run"], env=_OFFLINE
        )
        assert json_object(data=preview.stdout)["content_type"] == media_type
        route = router.post(url=f"{_SCREEN}/temporary-file").respond(
            json={"id": "temporary"}
        )
        result = runner.invoke(
            cli=main, args=args, env={"CODERPAD_SCREEN_API_KEY": "screen"}
        )
    assert json_object(data=result.stdout) == {"id": "temporary"}
    assert route.calls.last.request.content == content
    assert route.calls.last.request.headers["Content-Type"] == media_type


@pytest.mark.parametrize(argnames="size", argvalues=[0, 52_428_801])
def test_bad_logo(*, tmp_path: Path, size: int) -> None:
    """Reject oversized or unrecognized input before authentication."""
    path = tmp_path / "logo.png"
    with path.open(mode="wb") as stream:
        _ = stream.truncate(size)
    result = CliRunner().invoke(
        cli=main, args=[*_LOGO, str(object=path), "--dry-run"], env=_OFFLINE
    )
    assert result.exit_code == _USAGE_ERROR
