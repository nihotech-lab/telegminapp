from pydantic_settings import BaseSettings, SettingsConfigDict

def normalize_database_url(url: str) -> str:
    # Render may provide postgres://; SQLAlchemy expects postgresql://.
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg2://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url

class Settings(BaseSettings):
    app_name: str = "NIHO GAMES"
    environment: str = "development"
    database_url: str = "sqlite:///./niho_games.db"
    bot_token: str = ""
    jwt_secret: str = "CHANGE_ME"
    jwt_expire_minutes: int = 720
    telegram_auth_max_age_seconds: int = 86400
    admin_token: str = "CHANGE_ME_ADMIN"
    dev_auth_enabled: bool = False
    adsgram_block_id: str = ""
    adsgram_reward_points: int = 10
    adsgram_callback_secret: str = ""
    quiz_reward_points: int = 5

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
settings.database_url = normalize_database_url(settings.database_url)
