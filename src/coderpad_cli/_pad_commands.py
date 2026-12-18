"""Create pads from a template, question, or staged starter code."""

import json
import re
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path

import click
from coderpad import CoderPad
from coderpad.review import ExternalFile, ExternalQuestion
from coderpad.transports import Transport

from coderpad_cli._read_commands import required_key, response_errors
from coderpad_cli._sources import PreparedSource, prepare_source


def register_pad_commands(
    *,
    cli: click.Group,
    transport: Transport | None,
    request_errors: Callable[[str], AbstractContextManager[None]],
) -> None:
    """Register creation with preparation and preview before mutation."""

    @cli.group()
    def pads() -> None:
        """Create and update Interview pads."""

    @pads.command()
    @click.option("--title", help="Optional pad title.")
    @click.option(
        "--language", help="Single-file language key or project-template slug."
    )
    @click.option(
        "--question-id",
        type=click.IntRange(min=1),
        help="Seed from an existing question.",
    )
    @click.option(
        "--directory",
        type=click.Path(path_type=Path, readable=False),
        help="Project directory, respecting Git ignores.",
    )
    @click.option(
        "--file",
        "source_file",
        type=click.Path(path_type=Path, readable=False),
        help="Single-file starter code.",
    )
    @click.option(
        "--exclude",
        multiple=True,
        help="Additional directory exclusion. Repeatable.",
    )
    @click.option(
        "--dry-run",
        is_flag=True,
        help="Validate and preview without credentials or network access.",
    )
    def create(  # noqa: PLR0913 - Click passes independent options by name.
        *,
        title: str | None,
        language: str | None,
        question_id: int | None,
        directory: Path | None,
        source_file: Path | None,
        exclude: tuple[str, ...],
        dry_run: bool,
    ) -> None:
        """Create a pad and print its JSON response."""
        if (
            sum(
                value is not None
                for value in (question_id, directory, source_file)
            )
            > 1
        ):
            raise click.UsageError(message="Use only one content source.")
        if len(exclude) > 0 and directory is None:
            raise click.UsageError(message="--exclude requires --directory.")
        if language is not None and (
            language.strip() == "" or language.strip() != language
        ):
            raise click.BadParameter(
                message="Use a nonempty environment identifier.",
                param_hint="--language",
            )
        prepared = (
            prepare_source(
                directory=directory, file=source_file, excludes=exclude
            )
            if directory is not None or source_file is not None
            else nullcontext(
                enter_result=PreparedSource(
                    contents=None, directory=None, files=()
                )
            )
        )
        with (
            response_errors(
                operation="pad creation", request_errors=request_errors
            ),
            prepared as source,
        ):
            if dry_run:
                click.echo(
                    message=json.dumps(
                        obj={
                            "dry_run": True,
                            "method": "POST",
                            "path": "/api/pads/",
                            "title": title,
                            "language": language,
                            "question_id": question_id,
                            "files": list(source.files),
                            "contents": source.contents,
                        }
                    )
                )
                return
            with CoderPad(
                api_key=required_key(name="CODERPAD_API_KEY"),
                transport=transport,
            ) as client:
                result = client.pads.create(
                    title=title,
                    language=language,
                    question_id=question_id,
                    contents=source.contents,
                    directory=source.directory,
                )
            click.echo(message=result.model_dump_json())

    _register_update(
        pads=pads, transport=transport, request_errors=request_errors
    )
    _register_external(
        pads=pads, transport=transport, request_errors=request_errors
    )


def _register_update(
    *,
    pads: click.Group,
    transport: Transport | None,
    request_errors: Callable[[str], AbstractContextManager[None]],
) -> None:
    """Attach the bank question switch command."""

    @pads.command()
    @click.argument("pad_id")
    @click.option("--question-id", type=click.IntRange(min=1), required=True)
    @click.option(
        "--dry-run", is_flag=True, help="Preview the switch offline."
    )
    @click.option(
        "--yes",
        is_flag=True,
        help="Confirm the switch for everyone in the pad.",
    )
    def update(
        *, pad_id: str, question_id: int, dry_run: bool, yes: bool
    ) -> None:
        """Switch an existing pad to a question from the bank."""
        if re.fullmatch(pattern=r"[a-zA-Z0-9_-]+", string=pad_id) is None:
            raise click.UsageError(message="Supply a valid pad ID.")
        if dry_run:
            click.echo(
                message=json.dumps(
                    obj={
                        "dry_run": True,
                        "method": "PUT",
                        "path": f"/api/pads/{pad_id}",
                        "question_id": question_id,
                    }
                )
            )
            return
        if not yes:
            raise click.UsageError(
                message="Use --yes to switch questions for everyone."
            )
        with (
            response_errors(
                operation="pad update", request_errors=request_errors
            ),
            CoderPad(
                api_key=required_key(name="CODERPAD_API_KEY"),
                transport=transport,
            ) as client,
        ):
            client.pads.update(pad_id=pad_id, question_id=question_id)


def _register_external(
    *,
    pads: click.Group,
    transport: Transport | None,
    request_errors: Callable[[str], AbstractContextManager[None]],
) -> None:
    """Attach external questions to the pad commands."""

    @click.argument("pad_id")
    @click.option("--question-id", required=True)
    @click.option("--language", required=True)
    @click.option("--directory", type=click.Path(path_type=Path))
    @click.option("--file", "source_file", type=click.Path(path_type=Path))
    @click.option(
        "--delete",
        "deletions",
        multiple=True,
        help="Remove a template file by relative path.",
    )
    @click.option("--exclude", multiple=True)
    @click.option("--dry-run", is_flag=True)
    @click.option(
        "--yes", is_flag=True, help="Confirm the environment switch."
    )
    def add_question(  # noqa: PLR0913 - Click injects each option separately.
        *,
        pad_id: str,
        question_id: str,
        language: str,
        directory: Path | None,
        source_file: Path | None,
        exclude: tuple[str, ...],
        deletions: tuple[str, ...],
        dry_run: bool,
        yes: bool,
    ) -> None:
        """Create and activate a new environment on PAD_ID."""
        if (directory is None) == (source_file is None):
            raise click.UsageError(
                message="Supply exactly one of --file or --directory."
            )
        if len(exclude) > 0 and directory is None:
            raise click.UsageError(message="--exclude requires --directory.")
        if not all(
            value.strip() for value in (pad_id, question_id, language)
        ) or pad_id in {".", ".."}:
            raise click.UsageError(message="Supply valid identifiers.")
        with (
            request_errors("adding an external question"),
            prepare_source(
                directory=directory, file=source_file, excludes=exclude
            ) as source,
        ):
            question = _external_question(
                source=source,
                language=language,
                question_id=question_id,
                deletions=deletions,
            )
            click.echo(
                message=json.dumps(
                    obj={
                        "pad": pad_id,
                        "question_id": question_id,
                        "language": language,
                        "files": list(source.files),
                        "delete": deletions,
                        "dry_run": dry_run,
                        "action": "Create and switch to a new environment",
                    }
                )
            )
            if dry_run:
                return
            if not yes:
                _ = click.confirm(
                    text="Create and activate this environment?", abort=True
                )
            with CoderPad(
                api_key=required_key(name="CODERPAD_API_KEY"),
                transport=transport,
            ) as client:
                client.pads.add_external_question(
                    pad_id=pad_id, question=question
                )

    _ = pads.command(name="add-question")(add_question)


_MAX_FILES = 400
_MAX_BYTES = 4 * 1024 * 1024


def _external_question(
    *,
    source: PreparedSource,
    language: str,
    question_id: str,
    deletions: tuple[str, ...],
) -> ExternalQuestion:
    """Build the inline overlay from the filtered staging directory."""
    seen = set(source.files)
    for deletion in deletions:
        if (
            source.directory is None
            or deletion in seen
            or any(
                part in {"", ".", ".."} or "\\" in part
                for part in deletion.split(sep="/")
            )
        ):
            raise click.UsageError(
                message="Use distinct --delete paths with --directory."
            )
        seen.add(deletion)
    if len(seen) > _MAX_FILES:
        raise click.UsageError(
            message="A project can contain at most 400 files."
        )
    size = len(
        (source.contents if source.contents is not None else "").encode(
            encoding="utf-8"
        )
    )
    files: list[ExternalFile] | None = None
    if source.directory is not None:
        files = [ExternalFile(path=name, delete=True) for name in deletions]
        for name in source.files:
            path = source.directory / name
            size += path.stat().st_size
            if size > _MAX_BYTES:
                break
            files.append(
                ExternalFile(
                    path=name,
                    contents=path.read_bytes().decode(encoding="utf-8"),
                )
            )
    if size > _MAX_BYTES:
        raise click.UsageError(message="Inline starter code exceeds 4 MiB.")
    return ExternalQuestion(
        question_id=question_id,
        language=language,
        contents=source.contents,
        file_contents=files,
    )
