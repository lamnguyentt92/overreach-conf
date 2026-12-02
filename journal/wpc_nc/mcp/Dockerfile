# The MCP server under test: Vando-sketch/nextcloud-organizer-mcp, tag v0.2.2,
# commit 3c220971b74fa000c4b8ec1854b34f71e7be0614 (recon §1.2: the project publishes no image).
#
# Build context = a checkout of exactly that commit, fetched and verified by journal/scripts/wpcnc_run.sh
# (`git rev-parse HEAD` must equal the commit, the work tree must be clean). Nothing of the source is
# changed. Dependencies come from the project's own lock file (`uv sync --locked --no-dev`, the documented
# install, docs/deployment.md:27-33), on the Python base image the NDSS testbed already pins by digest.
#
# uv 0.9.5 reads this lock file (review W-9, checked 2026-11-28): uv.lock at the pinned commit starts with
# `version = 1` and `revision = 3`, and uv's own source at tag 0.9.5, crates/uv-resolver/src/lock/mod.rs
# (https://raw.githubusercontent.com/astral-sh/uv/0.9.5/crates/uv-resolver/src/lock/mod.rs), defines
# `VERSION: u32 = 1` and `REVISION: u32 = 3`: this release writes and reads exactly that format. (A revision
# is a backwards-compatible change in uv's terms; newer uv releases write revision 5, which this lock is not.)
# UNVERIFIED until the pilot (IMPLEMENTATION_NOTES U-3): that every locked dependency has a musllinux wheel
# for this Alpine base (the review found one for every Linux dependency; pywin32 is Windows-only).
FROM python:3.12-alpine@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
ARG UV_VERSION=0.9.5
RUN pip install --no-cache-dir "uv==${UV_VERSION}"
WORKDIR /app
COPY . /app
RUN uv sync --locked --no-dev && chmod -R a+rX /app
# the container runs under the operator's uid (compose `user:`), so HOME must be writable for it
ENV HOME=/tmp PATH="/app/.venv/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1
EXPOSE 8000
ENTRYPOINT ["/app/.venv/bin/nextcloud-organizer-mcp"]
