import hashlib
import re
from time import perf_counter, time
from urllib.parse import unquote, urlsplit

import httpx

from app.config import Settings
from app.models import INVALID_FILENAME_PATTERN, ObjectGrant
from app.security import BoundaryError


class Objects:
    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self.settings = settings
        self.client = client or httpx.Client(timeout=20, follow_redirects=False, trust_env=False)

    def validate_url(self, grant: ObjectGrant) -> None:
        parsed = urlsplit(grant.download_url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        expected_path = f"/{self.settings.minio_bucket}/{grant.object_key}"
        if (
            origin not in self.settings.minio_allowed_origins
            or parsed.username
            or parsed.password
            or parsed.fragment
            or parsed.scheme not in {"http", "https"}
            or unquote(parsed.path) != expected_path
        ):
            raise BoundaryError("FORBIDDEN", "object download destination is not authorized", 403)
        if (
            not grant.filename
            or len(grant.filename) > 255
            or re.search(INVALID_FILENAME_PATTERN, grant.filename)
        ):
            raise BoundaryError("INVALID_ARGUMENT", "invalid object filename", 400)

    def download(self, grant: ObjectGrant, expiry: int) -> bytes:
        self.validate_url(grant)
        if expiry <= time():
            raise BoundaryError("TASK_FAILED", "object grant expired", 409)
        try:
            started = perf_counter()
            with self.client.stream("GET", grant.download_url) as response:
                if response.status_code != 200:
                    raise BoundaryError("TASK_FAILED", "object download rejected", 502)
                content = bytearray()
                for block in response.iter_bytes():
                    if perf_counter() - started > 30:
                        raise BoundaryError(
                            "UPSTREAM_TIMEOUT", "object download time limit exceeded", 504
                        )
                    content.extend(block)
                    if len(content) > self.settings.max_file_bytes:
                        raise BoundaryError("INVALID_ARGUMENT", "object exceeds size limit", 413)
        except httpx.HTTPError as exc:
            raise BoundaryError("UPSTREAM_TIMEOUT", "object download unavailable", 504) from exc
        if hashlib.sha256(content).hexdigest() != grant.content_sha256:
            raise BoundaryError("TASK_FAILED", "object integrity check failed", 409)
        return bytes(content)
