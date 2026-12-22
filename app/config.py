from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "FinTrust Bank Fraud Investigation"
    app_env: str = "local"
    app_version: str = "0.1.0"
    debug: bool = False
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"
    auto_create_tables: bool = False

    jwt_secret_key: SecretStr | None = None
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "fintrust-fraud-api"
    jwt_access_token_expire_minutes: int = Field(default=30, ge=5, le=1440)
    auth_password_iterations: int = Field(default=600_000, ge=100_000, le=2_000_000)
    auth_bootstrap_admin_username: str = "demo.admin"
    auth_bootstrap_admin_email: str = "demo.admin@example.test"
    auth_bootstrap_admin_password: SecretStr | None = None
    auth_bootstrap_analyst_password: SecretStr | None = None
    rate_limit_enabled: bool = True
    rate_limit_requests_per_minute: int = Field(default=120, ge=1, le=10000)
    auth_rate_limit_requests_per_minute: int = Field(default=10, ge=1, le=1000)

    mysql_host: str = "127.0.0.1"
    mysql_port: int = Field(default=3306, ge=1, le=65535)
    mysql_database: str = "fintrust_fraud"
    mysql_user: str = "fintrust_app"
    mysql_password: SecretStr | None = None

    database_url: SecretStr | None = None
    database_pool_size: int = Field(default=5, ge=1, le=100)
    database_max_overflow: int = Field(default=10, ge=0, le=100)
    database_pool_timeout: int = Field(default=30, ge=1, le=300)
    database_pool_recycle: int = Field(default=1800, ge=60, le=86400)
    database_connect_timeout: int = Field(default=5, ge=1, le=60)

    gemini_api_key: SecretStr | None = None
    gemini_generation_model: str = "gemini-3.8-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dimensions: int = Field(default=256, ge=8, le=3072)
    gemini_timeout_seconds: int = Field(default=30, ge=1, le=120)
    gemini_max_attempts: int = Field(default=3, ge=1, le=5)
    gemini_retry_initial_delay_seconds: float = Field(default=0.5, ge=0.0, le=10.0)
    gemini_retry_max_delay_seconds: float = Field(default=4.0, ge=0.1, le=30.0)
    gemini_max_output_tokens: int = Field(default=2048, ge=128, le=8192)
    gemini_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    gemini_mock_mode: bool = False
    rag_top_k: int = Field(default=4, ge=1, le=20)
    rag_min_similarity: float = Field(default=0.25, ge=0.0, le=1.0)

    @field_validator("app_env", mode="before")
    @classmethod
    def normalize_app_env(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            normalized = value.strip().upper()
            allowed = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET"}
            if normalized not in allowed:
                raise ValueError(f"LOG_LEVEL must be one of: {', '.join(sorted(allowed))}")
            return normalized
        return value

    @field_validator("jwt_algorithm")
    @classmethod
    def validate_jwt_algorithm(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized != "HS256":
            raise ValueError("JWT_ALGORITHM must be HS256 for this symmetric-key implementation")
        return normalized

    @field_validator("mysql_host", "mysql_database", "mysql_user")
    @classmethod
    def validate_required_strings(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Database host, database name, and user cannot be empty")
        return stripped

    @field_validator("gemini_generation_model", "gemini_embedding_model")
    @classmethod
    def validate_gemini_model_names(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Gemini model names cannot be empty")
        return stripped

    @model_validator(mode="after")
    def validate_database_configuration(self) -> "Settings":
        database_url_value = (
            self.database_url.get_secret_value() if self.database_url is not None else None
        )
        if not database_url_value and self.mysql_password is None:
            raise ValueError(
                "Set MYSQL_PASSWORD in .env, or provide a complete DATABASE_URL instead"
            )
        jwt_secret = self.jwt_secret_key.get_secret_value() if self.jwt_secret_key is not None else ""
        if len(jwt_secret) < 32 or jwt_secret.startswith("replace-with"):
            raise ValueError("Set JWT_SECRET_KEY to a non-placeholder value with at least 32 characters")
        for field_name, secret in (
            ("AUTH_BOOTSTRAP_ADMIN_PASSWORD", self.auth_bootstrap_admin_password),
            ("AUTH_BOOTSTRAP_ANALYST_PASSWORD", self.auth_bootstrap_analyst_password),
        ):
            value = secret.get_secret_value() if secret is not None else None
            if value is not None and (len(value) < 12 or value.startswith("replace-with")):
                raise ValueError(f"Set {field_name} to a non-placeholder local development password")
        if self.is_production:
            if self.auth_bootstrap_admin_password is not None or self.auth_bootstrap_analyst_password is not None:
                raise ValueError("Bootstrap passwords must not be configured in production")
        return self

    @property
    def sqlalchemy_database_uri(self) -> str:
        """Return the complete SQLAlchemy connection URL without exposing it in settings dumps."""
        if self.database_url is not None:
            database_url_value = self.database_url.get_secret_value()
            if database_url_value:
                return database_url_value

        assert self.mysql_password is not None  # guaranteed by validate_database_configuration
        username = quote_plus(self.mysql_user)
        password = quote_plus(self.mysql_password.get_secret_value())
        return (
            f"mysql+pymysql://{username}:{password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
            "?charset=utf8mb4"
        )

    @property
    def is_production(self) -> bool:
        return self.app_env in {"prod", "production"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
