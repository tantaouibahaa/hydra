from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import Json

from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.markets import CanonicalMarket


@dataclass(frozen=True)
class PostgresConfig:
    dsn: str


class PostgresStore:
    def __init__(self, config: PostgresConfig) -> None:
        self.config = config

    def connect_message(self) -> str:
        return "postgres adapter ready; apply migrations before enabling writes"

    def apply_sql_file(self, path: Path) -> None:
        with psycopg2.connect(self.config.dsn) as connection:
            with connection.cursor() as cursor:
                cursor.execute(path.read_text())

    def save_raw_event(self, event: RawEventEnvelope) -> None:
        with psycopg2.connect(self.config.dsn) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO raw_events (
                      event_id,
                      source,
                      source_type,
                      source_url,
                      received_at,
                      observed_at,
                      payload_hash,
                      raw_object_path,
                      parser_version,
                      ingest_version,
                      metadata
                    )
                    VALUES (
                      %(event_id)s,
                      %(source)s,
                      %(source_type)s,
                      %(source_url)s,
                      %(received_at)s,
                      %(observed_at)s,
                      %(payload_hash)s,
                      %(raw_object_path)s,
                      %(parser_version)s,
                      %(ingest_version)s,
                      %(metadata)s
                    )
                    ON CONFLICT (event_id) DO UPDATE SET
                      source = EXCLUDED.source,
                      source_type = EXCLUDED.source_type,
                      source_url = EXCLUDED.source_url,
                      received_at = EXCLUDED.received_at,
                      observed_at = EXCLUDED.observed_at,
                      payload_hash = EXCLUDED.payload_hash,
                      raw_object_path = EXCLUDED.raw_object_path,
                      parser_version = EXCLUDED.parser_version,
                      ingest_version = EXCLUDED.ingest_version,
                      metadata = EXCLUDED.metadata
                    """,
                    {
                        "event_id": event.event_id,
                        "source": event.source,
                        "source_type": event.source_type,
                        "source_url": event.source_url,
                        "received_at": event.received_at,
                        "observed_at": event.observed_at,
                        "payload_hash": event.payload_hash,
                        "raw_object_path": event.raw_object_path,
                        "parser_version": event.parser_version,
                        "ingest_version": event.ingest_version,
                        "metadata": Json(event.metadata),
                    },
                )

    def save_canonical_market(self, market: CanonicalMarket) -> None:
        with psycopg2.connect(self.config.dsn) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO canonical_markets (
                      market_id,
                      raw_event_id,
                      polymarket_event_id,
                      condition_id,
                      token_ids,
                      slug,
                      question,
                      description,
                      rules_text,
                      resolution_source,
                      end_time,
                      category,
                      active,
                      closed,
                      negative_risk,
                      tick_size,
                      fee_config,
                      taker_order_delay,
                      group_key,
                      raw_payload
                    )
                    VALUES (
                      %(market_id)s,
                      %(raw_event_id)s,
                      %(polymarket_event_id)s,
                      %(condition_id)s,
                      %(token_ids)s,
                      %(slug)s,
                      %(question)s,
                      %(description)s,
                      %(rules_text)s,
                      %(resolution_source)s,
                      %(end_time)s,
                      %(category)s,
                      %(active)s,
                      %(closed)s,
                      %(negative_risk)s,
                      %(tick_size)s,
                      %(fee_config)s,
                      %(taker_order_delay)s,
                      %(group_key)s,
                      %(raw_payload)s
                    )
                    ON CONFLICT (market_id) DO UPDATE SET
                      raw_event_id = EXCLUDED.raw_event_id,
                      polymarket_event_id = EXCLUDED.polymarket_event_id,
                      condition_id = EXCLUDED.condition_id,
                      token_ids = EXCLUDED.token_ids,
                      slug = EXCLUDED.slug,
                      question = EXCLUDED.question,
                      description = EXCLUDED.description,
                      rules_text = EXCLUDED.rules_text,
                      resolution_source = EXCLUDED.resolution_source,
                      end_time = EXCLUDED.end_time,
                      category = EXCLUDED.category,
                      active = EXCLUDED.active,
                      closed = EXCLUDED.closed,
                      negative_risk = EXCLUDED.negative_risk,
                      tick_size = EXCLUDED.tick_size,
                      fee_config = EXCLUDED.fee_config,
                      taker_order_delay = EXCLUDED.taker_order_delay,
                      group_key = EXCLUDED.group_key,
                      raw_payload = EXCLUDED.raw_payload,
                      updated_at = now()
                    """,
                    _market_params(market),
                )


def _market_params(market: CanonicalMarket) -> dict[str, Any]:
    return {
        "market_id": market.market_id,
        "raw_event_id": market.raw_event_id,
        "polymarket_event_id": market.polymarket_event_id,
        "condition_id": market.condition_id,
        "token_ids": market.token_ids,
        "slug": market.slug,
        "question": market.question,
        "description": market.description,
        "rules_text": market.rules_text,
        "resolution_source": market.resolution_source,
        "end_time": market.end_time,
        "category": market.category,
        "active": market.active,
        "closed": market.closed,
        "negative_risk": market.negative_risk,
        "tick_size": market.tick_size,
        "fee_config": Json(market.fee_config),
        "taker_order_delay": market.taker_order_delay,
        "group_key": market.group_key,
        "raw_payload": Json(market.raw_payload),
    }
