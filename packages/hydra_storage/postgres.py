from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel

from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.rules import ParsedRule
from hydra_storage.metadata import MetadataStore
from hydra_storage.records import SPECS, spec_for

TYPED_TABLES = {"raw_events", "canonical_markets", "parsed_rules"}
GENERIC_TABLES = set(SPECS) - TYPED_TABLES


@dataclass(frozen=True)
class PostgresConfig:
    dsn: str


class PostgresStore(MetadataStore):
    """Postgres metadata backend; writes every record type (see migrations/postgres)."""

    backend = "postgres"

    def __init__(self, config: PostgresConfig) -> None:
        self.config = config
        self._connection = None

    def connect_message(self) -> str:
        return "postgres adapter ready; apply migrations before enabling writes"

    @property
    def connection(self):
        if self._connection is None or self._connection.closed:
            self._connection = psycopg2.connect(self.config.dsn)
            self._connection.autocommit = True
        return self._connection

    def close(self) -> None:
        if self._connection is not None and not self._connection.closed:
            self._connection.close()

    def apply_sql_file(self, path: Path) -> None:
        with self.connection.cursor() as cursor:
            cursor.execute(path.read_text())

    def execute(self, sql: str, params: Any = None) -> list[dict[str, Any]]:
        with self.connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(sql, params)
            if cursor.description is None:
                return []
            return [dict(row) for row in cursor.fetchall()]

    # MetadataStore --------------------------------------------------------------------
    def save_record(self, record_type: str, model: BaseModel) -> bool:
        spec = spec_for(record_type)
        if not isinstance(model, spec.model):
            raise TypeError(f"{record_type} expects {spec.model.__name__}")
        if record_type == "raw_events":
            self._save_raw_event(model)
        elif record_type == "canonical_markets":
            self._save_canonical_market(model)
        elif record_type == "parsed_rules":
            self._save_parsed_rule(model)
        else:
            self._save_generic(record_type, model)
        return True

    def list_records(self, record_type: str) -> list:
        spec = spec_for(record_type)
        if record_type == "raw_events":
            rows = self.execute("SELECT * FROM raw_events ORDER BY received_at")
            return [RawEventEnvelope.model_validate(row) for row in rows]
        if record_type == "canonical_markets":
            rows = self.execute("SELECT * FROM canonical_markets ORDER BY created_at")
            return [CanonicalMarket.model_validate(_market_row(row)) for row in rows]
        if record_type == "parsed_rules":
            rows = self.execute("SELECT * FROM parsed_rules ORDER BY created_at")
            return [ParsedRule.model_validate(row) for row in rows]
        rows = self.execute(
            f"SELECT payload FROM {spec.name} ORDER BY recorded_at NULLS FIRST, updated_at"
        )
        return [spec.model.model_validate(row["payload"]) for row in rows]

    # Writers --------------------------------------------------------------------------
    def _save_generic(self, record_type: str, model: BaseModel) -> None:
        spec = spec_for(record_type)
        assert spec.name in GENERIC_TABLES
        self.execute(
            f"""
            INSERT INTO {spec.name} (record_key, market_id, recorded_at, payload)
            VALUES (%(key)s, %(market_id)s, %(recorded_at)s, %(payload)s)
            ON CONFLICT (record_key) DO UPDATE SET
              market_id = EXCLUDED.market_id,
              recorded_at = EXCLUDED.recorded_at,
              payload = EXCLUDED.payload,
              updated_at = now()
            """,
            {
                "key": spec.key(model),
                "market_id": spec.market_id(model),
                "recorded_at": spec.recorded_at(model),
                "payload": Json(model.model_dump(mode="json")),
            },
        )

    def _save_raw_event(self, event: RawEventEnvelope) -> None:
        self.execute(
            """
            INSERT INTO raw_events (
              event_id, source, source_type, source_url, received_at, observed_at,
              payload_hash, raw_object_path, parser_version, ingest_version, metadata
            )
            VALUES (
              %(event_id)s, %(source)s, %(source_type)s, %(source_url)s, %(received_at)s,
              %(observed_at)s, %(payload_hash)s, %(raw_object_path)s, %(parser_version)s,
              %(ingest_version)s, %(metadata)s
            )
            ON CONFLICT (event_id) DO UPDATE SET
              source = EXCLUDED.source,
              source_type = EXCLUDED.source_type,
              source_url = EXCLUDED.source_url,
              observed_at = EXCLUDED.observed_at,
              payload_hash = EXCLUDED.payload_hash,
              raw_object_path = EXCLUDED.raw_object_path,
              parser_version = EXCLUDED.parser_version,
              ingest_version = EXCLUDED.ingest_version,
              metadata = EXCLUDED.metadata
            """,
            {**event.model_dump(), "metadata": Json(event.metadata)},
        )

    def _save_canonical_market(self, market: CanonicalMarket) -> None:
        self.execute(
            """
            INSERT INTO canonical_markets (
              market_id, raw_event_id, polymarket_event_id, condition_id, token_ids, slug,
              question, description, rules_text, resolution_source, end_time, category,
              active, closed, negative_risk, tick_size, fee_config, taker_order_delay,
              group_key, raw_payload
            )
            VALUES (
              %(market_id)s, %(raw_event_id)s, %(polymarket_event_id)s, %(condition_id)s,
              %(token_ids)s, %(slug)s, %(question)s, %(description)s, %(rules_text)s,
              %(resolution_source)s, %(end_time)s, %(category)s, %(active)s, %(closed)s,
              %(negative_risk)s, %(tick_size)s, %(fee_config)s, %(taker_order_delay)s,
              %(group_key)s, %(raw_payload)s
            )
            ON CONFLICT (market_id) DO UPDATE SET
              raw_event_id = COALESCE(EXCLUDED.raw_event_id, canonical_markets.raw_event_id),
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

    def _save_parsed_rule(self, rule: ParsedRule) -> None:
        self.execute(
            """
            INSERT INTO parsed_rules (
              market_id, parser_version, primary_source, resolution_deadline,
              allowed_edge_cases, excluded_edge_cases, regulation_time_only,
              measurement_window, source_confidence, ambiguity_flags,
              requires_manual_review, evidence
            )
            VALUES (
              %(market_id)s, %(parser_version)s, %(primary_source)s, %(resolution_deadline)s,
              %(allowed_edge_cases)s, %(excluded_edge_cases)s, %(regulation_time_only)s,
              %(measurement_window)s, %(source_confidence)s, %(ambiguity_flags)s,
              %(requires_manual_review)s, %(evidence)s
            )
            ON CONFLICT (market_id) DO UPDATE SET
              parser_version = EXCLUDED.parser_version,
              primary_source = EXCLUDED.primary_source,
              resolution_deadline = EXCLUDED.resolution_deadline,
              allowed_edge_cases = EXCLUDED.allowed_edge_cases,
              excluded_edge_cases = EXCLUDED.excluded_edge_cases,
              regulation_time_only = EXCLUDED.regulation_time_only,
              measurement_window = EXCLUDED.measurement_window,
              source_confidence = EXCLUDED.source_confidence,
              ambiguity_flags = EXCLUDED.ambiguity_flags,
              requires_manual_review = EXCLUDED.requires_manual_review,
              evidence = EXCLUDED.evidence
            """,
            rule.model_dump(),
        )


def _market_params(market: CanonicalMarket) -> dict[str, Any]:
    params = market.model_dump()
    params["fee_config"] = Json(market.fee_config)
    params["raw_payload"] = Json(market.raw_payload)
    return params


def _market_row(row: dict[str, Any]) -> dict[str, Any]:
    row = dict(row)
    row.pop("created_at", None)
    row.pop("updated_at", None)
    return row
