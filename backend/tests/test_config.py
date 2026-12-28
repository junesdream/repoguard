import pytest

from repoguard.config import REPO_ROOT, Settings

ENV_VARS = (
    "GITHUB_TOKEN",
    "OPENROUTER_API_KEY",
    "OPENROUTER_MODEL",
    "DATA_DIR",
    "API_TOKEN",
    "ALLOWED_REPO",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults_work_without_any_keys() -> None:
    settings = Settings(_env_file=None)

    assert settings.github_token is None
    assert settings.openrouter_api_key is None
    assert settings.data_dir == REPO_ROOT / "data"


def test_env_example_lists_every_setting_and_loads() -> None:
    example = REPO_ROOT / ".env.example"
    documented = {
        line.split("=", 1)[0].lstrip("# ")
        for line in example.read_text().splitlines()
        if "=" in line
    }

    assert documented == {name.upper() for name in Settings.model_fields}
    # Empty values in a freshly copied .env count as "not set".
    assert Settings(_env_file=example).github_token is None


def test_secrets_are_masked_when_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "example-value")

    settings = Settings(_env_file=None)

    assert "example-value" not in repr(settings)
    assert settings.github_token is not None
    assert settings.github_token.get_secret_value() == "example-value"
