import json
import os
from pathlib import Path

from hydra_schemas.domains import DomainConfig

# packages/hydra_domains/config.py -> repo root is two levels above the package dir.
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DOMAIN_CONFIG_DIR = REPO_ROOT / "config" / "domains"


def domain_config_dir() -> Path:
    override = os.environ.get("HYDRA_DOMAIN_CONFIG_DIR")
    return Path(override) if override else DEFAULT_DOMAIN_CONFIG_DIR


def domain_config_path(domain_id: str, *, root_dir: Path | None = None) -> Path:
    return (root_dir or domain_config_dir()) / f"{domain_id}.json"


def load_domain_config(
    domain_id: str,
    *,
    root_dir: Path | None = None,
) -> DomainConfig:
    path = domain_config_path(domain_id, root_dir=root_dir)
    if not path.exists():
        raise FileNotFoundError(f"domain config not found: {path}")

    payload = json.loads(path.read_text(encoding="utf-8"))
    return DomainConfig.model_validate(payload)
