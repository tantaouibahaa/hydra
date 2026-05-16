from dataclasses import dataclass


@dataclass(frozen=True)
class RedisConfig:
    url: str


class RedisStore:
    def __init__(self, config: RedisConfig) -> None:
        self.config = config

    def connect_message(self) -> str:
        return "redis adapter scaffolded; use for hot state after collectors are stable"

