"""Credential storage and the `beet vgmdb-auth` subcommand.

vgmdb.net sits behind Cloudflare: requests need a cf_clearance cookie paired
with the exact User-Agent it was issued for. The user solves the challenge in
their own browser, copies any vgmdb.net request as "cURL (bash)", and pastes
it into `beet vgmdb-auth`, which extracts, validates, and stores the pair.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import beets
from beets import ui
from beets.ui import Subcommand
from vgmdb_client import Client, VgmdbClientError
from vgmdb_client.auth import Credentials, CurlParseError

# Any stable, known-good album page works as a validation probe.
VALIDATION_ALBUM_ID = 4


def default_credentials_path() -> Path:
    """The default `vgmdb_credentials.json` path inside the beets config dir."""
    return Path(beets.config.config_dir()) / "vgmdb_credentials.json"


def load_credentials(path: Path) -> Credentials | None:
    """The stored credentials, or None when the file is missing or unusable."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Credentials(cf_clearance=data["cf_clearance"], user_agent=data["user_agent"])
    except (OSError, ValueError, KeyError):
        return None


def save_credentials(path: Path, credentials: Credentials) -> None:
    """Write `credentials` to `path` as JSON, creating parents and locking down permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "cf_clearance": credentials.cf_clearance,
        "user_agent": credentials.user_agent,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.chmod(path, 0o600)


def validate_credentials(credentials: Credentials) -> None:
    """Fetch one known album; raise ui.UserError when the credentials do not work."""
    try:
        with Client.from_credentials(credentials) as client:
            client.get_album(VALIDATION_ALBUM_ID)
    except VgmdbClientError as exc:
        raise ui.UserError(f"vgmdb credentials failed validation: {exc}") from exc


def store_credentials_from_curl(
    curl_text: str, path: Path, validate=validate_credentials
) -> Credentials:
    """Parse, validate, and persist credentials from a 'Copy as cURL' paste; returns them."""
    try:
        credentials = Credentials.from_curl(curl_text)
    except CurlParseError as exc:
        raise ui.UserError(f"could not parse the cURL paste: {exc}") from exc
    validate(credentials)
    save_credentials(path, credentials)
    return credentials


def read_curl_paste(prompt=ui.input_) -> str:
    """A multi-line paste terminated by an empty line (or EOF)."""
    ui.print_("Paste your browser's 'Copy as cURL' capture, then finish with an empty line:")
    lines = []
    while True:
        try:
            line = prompt()
        except EOFError:
            break
        if not line.strip():
            break
        lines.append(line)
    return "\n".join(lines)


def auth_command(plugin) -> Subcommand:
    """The `beet vgmdb-auth` subcommand bound to `plugin.credentials_path`."""
    command = Subcommand(
        "vgmdb-auth",
        help="store VGMdb Cloudflare credentials from a browser cURL paste",
    )

    def run(lib, opts, args):
        curl_text = read_curl_paste()
        if not curl_text.strip():
            raise ui.UserError(
                "empty paste; copy the request as 'cURL (bash)' from your browser devtools"
            )
        path = plugin.credentials_path
        store_credentials_from_curl(curl_text, path)
        ui.print_(f"vgmdb credentials saved to {path}")

    command.func = run
    return command
