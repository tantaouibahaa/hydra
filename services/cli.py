"""The `hydra` command line. Paper trading only: no command places orders."""

import json
import re
from pathlib import Path

import typer

from hydra_core.config import get_settings
from hydra_core.logging import configure_logging

app = typer.Typer(
    help="Hydra: Polymarket market intelligence and PAPER-trading research system.",
    no_args_is_help=True,
)


def parse_duration(value: str) -> float:
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([smh]?)\s*", value)
    if not match:
        raise typer.BadParameter("use a duration like 90s, 30m or 1h")
    number, unit = float(match.group(1)), match.group(2) or "s"
    return number * {"s": 1, "m": 60, "h": 3600}[unit]


@app.command()
def migrate(
    postgres: bool = typer.Option(True, help="Apply Postgres migrations."),
    clickhouse: bool = typer.Option(True, help="Apply ClickHouse migrations."),
) -> None:
    """Apply tracked Postgres and ClickHouse migrations (each file runs once)."""
    from hydra_storage.factory import open_clickhouse
    from hydra_storage.migrations import apply_clickhouse_migrations, apply_postgres_migrations
    from hydra_storage.postgres import PostgresConfig, PostgresStore

    if postgres:
        store = PostgresStore(PostgresConfig(get_settings().postgres_dsn))
        typer.echo(f"postgres: {apply_postgres_migrations(store) or 'up to date'}")
    if clickhouse:
        typer.echo(f"clickhouse: {apply_clickhouse_migrations(open_clickhouse()) or 'up to date'}")


@app.command("discover-tags")
def discover_tags(
    domain: str = typer.Option("policy_regulatory_business", help="Domain config id."),
    pages: int = typer.Option(14, min=1, help="Pages of 50 top-volume events to inspect."),
    write: bool = typer.Option(False, help="Pin the selected tag ids into the domain config."),
) -> None:
    """Find Gamma tags whose markets are mostly in-domain (optionally pin them)."""
    from services.jobs.discover_tags import discover_domain_tags, pin_tags, summarize

    selected, ranked = discover_domain_tags(domain, pages=pages)
    for row in summarize(ranked[:20]):
        mark = "*" if row["tag_id"] in {item.tag_id for item in selected} else " "
        typer.echo(
            f"{mark} {row['tag_id']:>7} {row['label'][:28]:28} events={row['events']:3} "
            f"domain_markets={row['domain_markets']:4} share={row['domain_share']:.2f}"
        )
    if write:
        pin_tags(domain, [item.tag_id for item in selected])
        typer.echo(f"pinned {len(selected)} tags into {domain}")


@app.command()
def run(
    domain: str = typer.Option("policy_regulatory_business", help="Domain config id."),
    duration: str = typer.Option("0s", help="Run length (e.g. 30m). 0s = one cycle."),
    cycle: str = typer.Option("60s", help="Seconds between pipeline cycles."),
    stream: bool = typer.Option(True, help="Run the CLOB WebSocket stream alongside."),
    max_stream_tokens: int = typer.Option(200, min=2, help="Cap on streamed asset ids."),
    scan_events: int = typer.Option(25, min=0, help="Neg-risk events to scan per cycle."),
    paper_size: float = typer.Option(25.0, min=1.0, help="Paper order size in shares."),
    follow_min_notional: float = typer.Option(
        500.0, min=0.0, help="Minimum USDC notional of a taker print for large_print_follow."
    ),
    horizon: str = typer.Option("300s", help="Mark-to-market horizon after a decision."),
    metadata_backend: str = typer.Option(None, help="local, postgres or none."),
    clickhouse: bool = typer.Option(True, help="Write books/streams to ClickHouse."),
) -> None:
    """Run the end-to-end paper pipeline for a domain."""
    from services.pipeline import Pipeline, PipelineConfig

    configure_logging(get_settings().log_level)
    config = PipelineConfig(
        domain_id=domain,
        metadata_backend=metadata_backend,
        duration_seconds=parse_duration(duration),
        cycle_seconds=parse_duration(cycle),
        stream=stream,
        max_stream_tokens=max_stream_tokens,
        scan_events=scan_events,
        paper_size=paper_size,
        follow_min_notional=follow_min_notional,
        horizon_seconds=parse_duration(horizon),
        use_clickhouse=clickhouse,
    )
    summary = Pipeline(config).run()
    typer.echo(
        json.dumps(
            {
                key: summary.get(key)
                for key in ("run_id", "metadata_counts", "clickhouse_counts", "stream")
            },
            indent=2,
        )
    )


@app.command()
def stream(
    domain: str = typer.Option("policy_regulatory_business", help="Domain whose tokens to stream."),
    duration: str = typer.Option("60s", help="How long to stream."),
    max_tokens: int = typer.Option(200, min=2, help="Cap on streamed asset ids."),
) -> None:
    """Stream the CLOB market channel for a domain's markets into ClickHouse."""
    import asyncio

    from hydra_polymarket.websocket import MarketStream, MarketStreamProcessor, clickhouse_sink
    from hydra_storage.factory import open_clickhouse
    from services.pipeline import CycleStats, Pipeline, PipelineConfig

    configure_logging(get_settings().log_level)
    pipeline = Pipeline(
        PipelineConfig(domain_id=domain, max_stream_tokens=max_tokens, metadata_backend="none")
    )
    stats = CycleStats(cycle=0, started_at="")
    pipeline.refresh_markets(stats)
    pipeline.refresh_events()
    tokens = pipeline.tracked_tokens()
    store = open_clickhouse()
    market_stream = MarketStream(
        tokens, processor=MarketStreamProcessor(), sink=clickhouse_sink(store)
    )
    result = asyncio.run(market_stream.run(duration=parse_duration(duration)))
    typer.echo(json.dumps({"assets": len(tokens), **result.__dict__, **store.table_counts()}))


@app.command()
def report(
    out: Path = typer.Option(Path("reports/hydra-report.html"), help="Output HTML path."),
    source: str = typer.Option("live", help="live (local stores) or sample (committed data)."),
    sample_dir: Path = typer.Option(None, help="Sample dataset directory."),
    plotlyjs: str = typer.Option("inline", help="inline (fully offline) or cdn."),
) -> None:
    """Write the static HTML report (discrepancies, replay, latency, PnL waterfall)."""
    from hydra_report.data import load_live_dataset, load_sample_dataset
    from hydra_report.render import render_report

    dataset = load_sample_dataset(sample_dir) if source == "sample" else load_live_dataset()
    path = render_report(dataset, out, plotlyjs=plotlyjs)
    typer.echo(f"wrote {path}")


@app.command("export-sample")
def export_sample(
    out: Path = typer.Option(None, help="Directory for the sample dataset."),
    max_replays: int = typer.Option(6, help="Replay windows to keep."),
) -> None:
    """Export a small, self-contained dataset from the live stores for offline reports."""
    from hydra_report.data import export_sample_dataset

    path = export_sample_dataset(out, max_replays=max_replays)
    typer.echo(f"wrote {path}")


@app.command()
def stats() -> None:
    """Row counts for the metadata store and ClickHouse stream tables."""
    from hydra_storage.factory import open_clickhouse, open_metadata_store

    payload = {"metadata": open_metadata_store().count_records()}
    try:
        payload["clickhouse"] = open_clickhouse().table_counts()
    except Exception as exc:  # noqa: BLE001
        payload["clickhouse"] = {"error": str(exc)}
    typer.echo(json.dumps(payload, indent=2))


@app.command()
def api(
    host: str = typer.Option(None, help="Bind host."),
    port: int = typer.Option(None, help="Bind port."),
) -> None:
    """Serve the read-only FastAPI endpoints."""
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "hydra_api.main:app", host=host or settings.api_host, port=port or settings.api_port
    )


def main() -> None:
    app()


if __name__ == "__main__":
    main()
