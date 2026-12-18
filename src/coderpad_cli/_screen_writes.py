"""Validate Screen campaign definitions and temporary logo uploads."""

import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Literal

import click
from coderpad import CoderPad, ScreenCampaignCreation
from pydantic import ValidationError

_MAX_BYTES = 52_428_800


def _logo_type(
    *, content: bytes
) -> Literal["image/png", "image/jpeg", "image/gif"]:
    """Choose a media type from the file signature."""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    raise click.UsageError(message="Supply a PNG, JPEG or GIF logo.")


def register_screen_writes(
    *,
    screen: click.Group,
    campaigns: click.Group,
    client_for_region: Callable[[str], CoderPad],
    errors: Callable[[str], AbstractContextManager[None]],
) -> None:
    """Register Screen writes with offline previews."""
    region_option = click.option(
        "--region",
        type=click.Choice(choices=["us", "eu"]),
        default="us",
        show_default=True,
        help="Screen server region.",
    )
    preview = click.option(
        "--dry-run", is_flag=True, help="Validate and preview offline."
    )

    @campaigns.command()
    @click.argument(
        "definition",
        type=click.Path(path_type=Path, exists=True, dir_okay=False),
    )
    @region_option
    @preview
    def create(*, definition: Path, region: str, dry_run: bool) -> None:
        """Create a campaign from a JSON file and print the response."""
        with errors("campaign creation"):
            try:
                campaign = ScreenCampaignCreation.model_validate_json(
                    json_data=definition.read_bytes()
                )
            except ValidationError as error:
                issue = error.errors(
                    include_input=False, include_context=False
                )[0]
                location = (
                    ".".join(str(object=item) for item in issue["loc"])
                    if len(issue["loc"]) > 0
                    else "root"
                )
                msg = f"Invalid campaign at {location} ({issue['type']})."
                raise click.UsageError(message=msg) from None
            if dry_run:
                click.echo(
                    message=json.dumps(
                        obj={
                            "dry_run": True,
                            "region": region,
                            "method": "POST",
                            "path": "/campaigns",
                            "body": campaign.model_dump(
                                mode="json", exclude_none=True
                            ),
                        }
                    )
                )
                return
            with client_for_region(region) as client:
                result = client.screen.campaigns.create(
                    name=campaign.name,
                    questions=campaign.questions,
                    settings=campaign.settings,
                    team_id=campaign.team_id,
                    product=campaign.product,
                    automation=campaign.automation,
                    communication=campaign.communication,
                )
            click.echo(message=result.model_dump_json())

    @click.argument(
        "logo", type=click.Path(path_type=Path, exists=True, dir_okay=False)
    )
    @region_option
    @preview
    def upload_logo(*, logo: Path, region: str, dry_run: bool) -> None:
        """Upload a temporary test logo and print its ID as JSON."""
        with errors("logo upload"):
            with logo.open(mode="rb") as stream:
                content = stream.read(_MAX_BYTES + 1)
            if len(content) > _MAX_BYTES:
                raise click.UsageError(message="Logo exceeds 50 MiB.")
            media_type = _logo_type(content=content)
            if dry_run:
                click.echo(
                    message=json.dumps(
                        obj={
                            "dry_run": True,
                            "region": region,
                            "method": "POST",
                            "path": "/temporary-file",
                            "content_type": media_type,
                            "bytes": len(content),
                        }
                    )
                )
                return
            with client_for_region(region) as client:
                result = client.screen.temporary_files.upload(
                    content=content, content_type=media_type
                )
            click.echo(message=result.model_dump_json())

    _ = screen.command(name="upload-logo")(upload_logo)
