"""Find secrets with detect-secrets. The value of a secret is never passed on."""

from pathlib import Path

from detect_secrets.core.scan import scan_file
from detect_secrets.settings import default_settings

from repoguard.scanners.schemas import Evidence

# Without this filter, "# pragma: allowlist secret" in a pull request would hide a secret.
ALLOWLIST_FILTER = "detect_secrets.filters.allowlist.is_line_allowlisted"


def scan_secrets(path: Path) -> list[Evidence]:
    # The settings of detect-secrets are global, so this is not safe to run in threads.
    with default_settings() as settings:
        settings.disable_filters(ALLOWLIST_FILTER)
        secrets = list(scan_file(str(path)))
    return [
        Evidence(
            scanner="detect-secrets",
            rule=secret.type,
            file=str(path),
            line=secret.line_number,
            message=f"Possible secret of type {secret.type}",
        )
        for secret in secrets
    ]
