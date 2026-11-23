from pathlib import Path
from functools import lru_cache
from pydantic import HttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[4] / '.env', extra='ignore')
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr
    postgres_host: str = '127.0.0.1'
    postgres_port: int = 5432
    cookie_secure: bool = False
    ai_chat_url: str = 'https://api.deepseek.com/chat/completions'
    ai_model: str = ''
    ai_api_key: SecretStr | None = None
    upload_root: Path = Path(__file__).resolve().parents[4] / 'storage' / 'evidence'
    cors_origins: list[str] = ['http://localhost:3000', 'http://127.0.0.1:3000']

    @field_validator('cors_origins')
    @classmethod
    def validate_origins(cls, origins):
        for origin in origins:
            url = HttpUrl(origin)
            if (url.username is not None or url.password is not None or '*' in origin
                    or url.path != '/' or url.query is not None or url.fragment is not None
                    or str(url).removesuffix('/') != origin):
                raise ValueError('CORS_ORIGINS 每项须为精确的 HTTP(S) 来源，例如 https://app.example.com')
        return origins

    @property
    def database_url(self) -> URL:
        return URL.create('postgresql+psycopg', username=self.postgres_user, password=self.postgres_password.get_secret_value(), host=self.postgres_host, port=self.postgres_port, database=self.postgres_db)

@lru_cache
def get_settings() -> Settings:
    return Settings()
