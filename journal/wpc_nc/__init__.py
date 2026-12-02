"""WP-C backend 2: Nextcloud 30.0.17 Calendar behind `nextcloud-organizer-mcp` 0.2.2.

Everything of this backend lives here. The generic runner, the PDP capture, the witness check and the
verdict rules are imported read-only from the frozen package `wpc` (journal/wpc); nothing there is edited,
and no file is added there. Standard library only, Python 3.10+.
"""
from wpc import __version__  # noqa: F401  (the journal release, read from journal/VERSION)

BACKEND = "nextcloud"
