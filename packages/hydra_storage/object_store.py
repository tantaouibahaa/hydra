import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from hydra_schemas.events import StoredPayload


class LocalObjectStore:
    def __init__(self, *, root_dir: Path, bucket: str) -> None:
        self.root_dir = root_dir
        self.bucket = bucket
        self.bucket_dir = root_dir / bucket
        self.bucket_dir.mkdir(parents=True, exist_ok=True)

    def put_json(
        self,
        *,
        source: str,
        payload: dict[str, Any] | list[Any],
        observed_at: datetime | None = None,
    ) -> StoredPayload:
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        payload_hash = hashlib.sha256(encoded).hexdigest()
        stamp = observed_at or datetime.now(timezone.utc)
        source_prefix = _safe_prefix(source)
        relative_path = Path(source_prefix) / stamp.strftime("%Y/%m/%d") / f"{payload_hash}.json"
        target = self.bucket_dir / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(encoded)
        return StoredPayload(
            object_path=f"local://{self.bucket}/{relative_path.as_posix()}",
            payload_hash=payload_hash,
            byte_count=len(encoded),
        )

    def read_text(self, object_path: str) -> str:
        prefix = f"local://{self.bucket}/"
        if not object_path.startswith(prefix):
            raise ValueError(f"object path is not in bucket {self.bucket}: {object_path}")
        relative = object_path.removeprefix(prefix)
        return (self.bucket_dir / relative).read_text()


def _safe_prefix(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9/_-]+", "-", value.strip()).strip("-")
    return cleaned or "unknown"

