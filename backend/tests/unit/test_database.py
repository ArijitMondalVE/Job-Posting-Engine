from app.database.session import build_async_database_config


def test_neon_url_normalization_and_ssl() -> None:
    raw = (
        "postgresql://neondb_owner:secret@ep-cool-123.us-east-2.aws.neon.tech/"
        "neondb?sslmode=require&channel_binding=require"
    )
    clean_url, connect_args = build_async_database_config(raw)
    assert clean_url == (
        "postgresql+asyncpg://neondb_owner:secret@"
        "ep-cool-123.us-east-2.aws.neon.tech/neondb"
    )
    assert connect_args == {"ssl": True}
