from hydra_domains.config import load_domain_config


def test_load_policy_regulatory_business_domain_config() -> None:
    config = load_domain_config("policy_regulatory_business")

    assert config.domain_id == "policy_regulatory_business"
    assert config.watch_sources
    assert "sec.gov" in config.source_domains
    assert "approval" in config.market_keywords


def test_domain_config_loads_independent_of_cwd(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    config = load_domain_config("policy_regulatory_business")

    assert config.domain_id == "policy_regulatory_business"
