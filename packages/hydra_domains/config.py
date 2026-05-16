import json
from pathlib import Path

from hydra_schemas.domains import DomainConfig


DEFAULT_DOMAIN_CONFIG_DIR = Path("config/domains")


def load_domain_config(
    domain_id: str,
    *,
    root_dir: Path = DEFAULT_DOMAIN_CONFIG_DIR,
) -> DomainConfig:
    path = root_dir / f"{domain_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"domain config not found: {path}")

    payload = json.loads(path.read_text(encoding="utf-8"))
    return DomainConfig.model_validate(payload)
