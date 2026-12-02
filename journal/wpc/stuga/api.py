"""Small REST client for Stuga's HTTP API (seeding and state toggles only; recon §2.2).

Routes and bodies follow journal/wp-c/stuga/01_SETUP_RECON.md §2.2-2.3 and the v0.2.1 route table
(`services/node/src/http/routes.ts`). Tokens and passwords are held in memory only: this module never
prints, logs or writes them, and `ApiError` carries only method, path, status and the server's message.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Optional


class ApiError(Exception):
    def __init__(self, method: str, path: str, status: int, message: str):
        super().__init__(f"{method} {path} -> HTTP {status}: {message[:300]}")
        self.method, self.path, self.status, self.message = method, path, status, message


class Session:
    """One person's session (or none) against one Stuga node."""

    def __init__(self, base: str, token: Optional[str] = None, workspace_id: Optional[str] = None,
                 timeout: int = 30):
        self.base = base.rstrip("/")
        self._token = token
        self.workspace_id = workspace_id
        self.timeout = timeout

    def __repr__(self) -> str:                       # never show the token
        return f"Session(base={self.base!r}, workspace_id={self.workspace_id!r}, authenticated={bool(self._token)})"

    def with_workspace(self, workspace_id: str) -> "Session":
        return Session(self.base, self._token, workspace_id, self.timeout)

    def request(self, method: str, path: str, body: Any = None, ok=(200, 201, 204)) -> Any:
        headers = {"Accept": "application/json", "User-Agent": "overreach-wpc-seed"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if self.workspace_id:
            headers["x-stuga-workspace"] = self.workspace_id
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                status, raw = resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace") if e.fp else ""
            try:
                msg = json.loads(raw)
                msg = str(msg.get("message") or msg.get("error") or raw) if isinstance(msg, dict) else raw
            except ValueError:
                msg = raw
            raise ApiError(method, path, e.code, msg) from None
        if status not in ok:
            raise ApiError(method, path, status, raw)
        if not raw.strip():
            return None
        try:
            return json.loads(raw)
        except ValueError:
            return raw

    def get(self, path: str) -> Any:
        return self.request("GET", path)

    def post(self, path: str, body: Any = None) -> Any:
        return self.request("POST", path, body if body is not None else {})

    def put(self, path: str, body: Any) -> Any:
        return self.request("PUT", path, body)

    def patch(self, path: str, body: Any) -> Any:
        return self.request("PATCH", path, body)


def login(base: str, username: str, password: str) -> Session:
    """POST /auth/login -> session (recon §2.2). Raises ApiError(401) for a wrong or unknown account."""
    out = Session(base).post("/auth/login", {"username": username, "password": password})
    return Session(base, out["access_token"])


def register(base: str, username: str, password: str, *, setup_code: Optional[str] = None,
             invite: Optional[str] = None, name: Optional[str] = None) -> Session:
    """POST /auth/register: the first account needs `setup_code`, every later one an `invite`."""
    body = {"username": username, "password": password}
    if name:
        body["name"] = name
    if setup_code:
        body["setup_code"] = setup_code
    if invite:
        body["invite"] = invite
    out = Session(base).post("/auth/register", body)
    return Session(base, out["access_token"])
