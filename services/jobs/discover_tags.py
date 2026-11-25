"""Data-driven Gamma tag discovery for a domain.

Pulls the most active events, scores every market against the domain matcher and keeps the
tags whose markets are mostly in-domain. ``--write`` pins the chosen ids into the domain
config's ``gamma_tag_ids`` so live collection queries those tags instead of the firehose.
"""

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field

from hydra_core.config import get_settings
from hydra_domains.config import domain_config_path, load_domain_config
from hydra_domains.matcher import score_market_for_domain
from hydra_polymarket.gamma import GammaClient, normalize_gamma_event

# Platform/housekeeping tags that say nothing about a market's subject.
NON_TOPICAL_TAG = re.compile(r"reward|parlay|recurring|hide|featured|deprec|daily|weekly", re.I)


@dataclass
class TagStats:
    tag_id: int
    label: str
    events: int = 0
    markets: int = 0
    domain_markets: int = 0
    sample_titles: list[str] = field(default_factory=list)

    @property
    def domain_share(self) -> float:
        return self.domain_markets / self.markets if self.markets else 0.0


def discover_domain_tags(
    domain_id: str,
    *,
    pages: int = 6,
    page_size: int = 50,
    min_domain_markets: int = 3,
    min_events: int = 2,
    min_share: float = 0.4,
    max_tags: int = 12,
    client: GammaClient | None = None,
) -> tuple[list[TagStats], list[TagStats]]:
    """Return (selected, all_stats) sorted by in-domain market count."""
    settings = get_settings()
    config = load_domain_config(domain_id)
    client = client or GammaClient(
        base_url=settings.gamma_base_url, timeout_seconds=settings.request_timeout_seconds
    )
    stats: dict[int, TagStats] = {}
    for payload in client.iter_events(pages=pages, page_size=page_size):
        event = normalize_gamma_event(payload)
        open_markets = [market for market in event.markets if market.closed is not True]
        in_domain = sum(
            1 for market in open_markets if score_market_for_domain(market, config) is not None
        )
        for tag_id, label in zip(event.tag_ids, event.tags, strict=False):
            entry = stats.setdefault(tag_id, TagStats(tag_id=tag_id, label=label))
            entry.events += 1
            entry.markets += len(open_markets)
            entry.domain_markets += in_domain
            if in_domain and len(entry.sample_titles) < 3:
                entry.sample_titles.append(event.title)
    ranked = sorted(
        stats.values(), key=lambda item: (item.domain_markets, item.domain_share), reverse=True
    )
    selected = [
        item
        for item in ranked
        if item.domain_markets >= min_domain_markets
        and item.events >= min_events
        and item.domain_share >= min_share
        and not NON_TOPICAL_TAG.search(item.label)
    ][:max_tags]
    return selected, ranked


def pin_tags(domain_id: str, tag_ids: list[int]) -> None:
    path = domain_config_path(domain_id)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["gamma_tag_ids"] = sorted(set(tag_ids))
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def summarize(stats: list[TagStats]) -> list[dict]:
    grouped = defaultdict(list)
    for item in stats:
        grouped["tags"].append(
            {
                "tag_id": item.tag_id,
                "label": item.label,
                "events": item.events,
                "markets": item.markets,
                "domain_markets": item.domain_markets,
                "domain_share": round(item.domain_share, 3),
                "examples": item.sample_titles,
            }
        )
    return grouped["tags"]
