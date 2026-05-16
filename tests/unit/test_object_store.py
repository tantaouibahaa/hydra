from hydra_storage.object_store import LocalObjectStore


def test_local_object_store_is_content_addressed(tmp_path) -> None:
    store = LocalObjectStore(root_dir=tmp_path, bucket="hydra-test")
    payload = {"market": "abc", "value": 1}

    first = store.put_json(source="polymarket/gamma/markets", payload=payload)
    second = store.put_json(source="polymarket/gamma/markets", payload=payload)

    assert first.payload_hash == second.payload_hash
    assert first.object_path == second.object_path
    assert store.read_text(first.object_path) == '{"market":"abc","value":1}'

