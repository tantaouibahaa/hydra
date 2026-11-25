import typer

from hydra_domains.config import load_domain_config

app = typer.Typer(help="List configured authoritative sources for one Hydra domain.")


@app.command()
def run(
    domain: str = typer.Option(
        "policy_regulatory_business",
        help="Domain config id under config/domains.",
    ),
) -> None:
    config = load_domain_config(domain)
    for source in config.watch_sources:
        typer.echo(source.model_dump_json())


def main() -> None:
    app()


if __name__ == "__main__":
    main()
