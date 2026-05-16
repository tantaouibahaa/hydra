from dataclasses import dataclass


@dataclass(frozen=True)
class ClickHouseConfig:
    url: str


class ClickHouseStore:
    def __init__(self, config: ClickHouseConfig) -> None:
        self.config = config

    def connect_message(self) -> str:
        return "clickhouse adapter scaffolded; apply migrations before enabling writes"

