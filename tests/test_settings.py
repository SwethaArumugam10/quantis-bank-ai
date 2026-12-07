from app.config.settings import Settings


def test_checkpoint_dsn_removes_sqlalchemy_driver_suffix():
    settings = Settings(
        database_url="postgresql+psycopg2://user:pass@localhost/quantis",
        jwt_secret_key="test-key",
    )

    assert settings.checkpoint_dsn == "postgresql://user:pass@localhost/quantis"
