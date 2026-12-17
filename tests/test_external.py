"""Adding external questions creates an environment exactly once."""

from pathlib import Path

import httpx
import pytest
import respx
from click.testing import CliRunner

from coderpad_cli import main
from tests.json_support import json_object


@pytest.mark.parametrize(argnames="project", argvalues=[True, False])
def test_add_question(*, tmp_path: Path, project: bool) -> None:
    """Preview offline and send the selected text with confirmation."""
    source = tmp_path / "main.py"
    _ = source.write_bytes(data=b"pass\r\n")
    args = [
        "pads",
        "add-question",
        "demo",
        "--question-id",
        "external",
        "--language",
    ]
    if project:
        args.extend(
            [
                "multifile_python",
                "--delete",
                "obsolete.py",
                "--directory",
                str(object=tmp_path),
            ]
        )
    else:
        args.extend(["python", "--file", str(object=source)])
    runner = CliRunner()
    with respx.mock() as router:
        route = router.post(
            url="https://app.coderpad.io/api/pads/demo/add_question"
        ).respond(status_code=204)
        preview = runner.invoke(cli=main, args=[*args, "--dry-run"])
        assert preview.exit_code == 0, preview.output
        assert not route.called
        result = runner.invoke(
            cli=main, args=[*args, "--yes"], env={"CODERPAD_API_KEY": "test"}
        )
        assert result.exit_code == 0, result.output
        assert route.call_count == 1
        body = json_object(data=route.calls.last.request.content)
        if project:
            assert body["file_contents"] == [
                {"path": "obsolete.py", "delete": True},
                {"path": "main.py", "contents": "pass\r\n"},
            ]
        else:
            assert body["contents"] == "pass\r\n"


def test_external_validation(*, tmp_path: Path) -> None:
    """Invalid inputs and declined confirmation never send requests."""
    source = tmp_path / "demo.py"
    _ = source.write_bytes(data=b"pass")
    runner = CliRunner()
    args = [
        "pads",
        "add-question",
        "demo",
        "--language",
        "python",
        "--question-id",
        "demo",
    ]
    file = ["--file", str(object=source)]
    for options in [
        args,
        [*args, *file, "--exclude", "x"],
        [*args[:-1], " ", *file],
        [*args, *file, "--delete", "demo.py"],
        [*args, *file],
    ]:
        result = runner.invoke(cli=main, args=options, input="n\n")
        assert result.exit_code != 0
    _ = source.write_bytes(data=b"x" * (4 * 1024 * 1024 + 1))
    args.extend(["--directory", str(object=tmp_path), "--dry-run"])
    assert "4 MiB" in runner.invoke(cli=main, args=args).output
    for i in range(400):
        (tmp_path / str(object=i)).touch()
    assert "400 files" in runner.invoke(cli=main, args=args).output


@pytest.mark.parametrize(argnames="timeout", argvalues=[True, False])
def test_external_failure(*, tmp_path: Path, timeout: bool) -> None:
    """Do not retry uncertain submissions or reveal private errors."""
    source = tmp_path / "main.py"
    _ = source.write_bytes(data=b"pass")
    with respx.mock(assert_all_mocked=True) as router:
        route = router.post(
            url="https://app.coderpad.io/api/pads/demo/add_question"
        )
        if timeout:
            _ = route.mock(side_effect=httpx.ReadTimeout(message="secret"))
        else:
            _ = route.respond(status_code=403, json={"message": "secret"})
        result = CliRunner().invoke(
            cli=main,
            args=[
                "pads",
                "add-question",
                "demo",
                "--question-id",
                "example",
                "--language",
                "python",
                "--file",
                str(object=source),
                "--yes",
            ],
            env={"CODERPAD_API_KEY": "test"},
        )
        assert result.exit_code == 1
        assert "secret" not in result.output
        assert route.call_count == 1
