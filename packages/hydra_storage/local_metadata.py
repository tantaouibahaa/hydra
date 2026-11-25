import json
from pathlib import Path

from pydantic import BaseModel

from hydra_storage.metadata import MetadataStore
from hydra_storage.records import spec_for


class LocalMetadataStore(MetadataStore):
    """Append-only JSONL metadata, one file per record type.

    Writes are idempotent: a record whose key and content already exist is not appended
    again, and readers return the latest version per key. Re-running a stage therefore
    never duplicates rows.
    """

    backend = "local"

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = Path(root_dir)
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self._index: dict[str, dict[str, str]] = {}

    def save_record(self, record_type: str, model: BaseModel) -> bool:
        spec = spec_for(record_type)
        if not isinstance(model, spec.model):
            raise TypeError(f"{record_type} expects {spec.model.__name__}")
        line = model.model_dump_json()
        key = spec.key(model)
        index = self._load_index(record_type)
        if index.get(key) == line or (spec.immutable and key in index):
            return False
        with (self.root_dir / spec.filename).open("a", encoding="utf-8") as handle:
            handle.write(line)
            handle.write("\n")
        index[key] = line
        return True

    def list_records(self, record_type: str) -> list:
        spec = spec_for(record_type)
        latest: dict[str, BaseModel] = {}
        for row in self.read_jsonl(spec.filename):
            model = spec.model.model_validate(row)
            latest[spec.key(model)] = model
        return list(latest.values())

    def read_jsonl(self, filename: str) -> list[dict]:
        target = self.root_dir / filename
        if not target.exists():
            return []
        return [json.loads(line) for line in target.read_text().splitlines() if line.strip()]

    def _load_index(self, record_type: str) -> dict[str, str]:
        if record_type not in self._index:
            spec = spec_for(record_type)
            index: dict[str, str] = {}
            target = self.root_dir / spec.filename
            if target.exists():
                for line in target.read_text().splitlines():
                    if not line.strip():
                        continue
                    model = spec.model.model_validate_json(line)
                    index[spec.key(model)] = model.model_dump_json()
            self._index[record_type] = index
        return self._index[record_type]
