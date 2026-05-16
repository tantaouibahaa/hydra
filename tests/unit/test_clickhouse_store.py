from hydra_storage.clickhouse import _split_statements


def test_split_clickhouse_migration_statements() -> None:
    statements = _split_statements("CREATE DATABASE x; CREATE TABLE y (id String);")

    assert statements == ["CREATE DATABASE x", "CREATE TABLE y (id String)"]
