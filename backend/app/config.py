from pydantic_settings import BaseSettings, SettingsConfigDict



class Settings(BaseSettings):
    """Every value can be overriden by an environment variable of the same name."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://docs:docs@localhost:5432/docs"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "dev-only-secret-change-me-0123456789abcdef"
    jwt_hours: int = 24

    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "documents"
    s3_access_key: str = "local"
    s3_secret_key: str = "local"
    max_upload_mb: int = 20
    max_pages: int = 300

    models: str = "fake"
    embedding_model: str  = "BAAI/bge-m3"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"

    chunk_tokens: int = 500
    chunk_overlap: int = 80

    retrieval_mode: str = "hybrid" # "vector" or "hybrid"
    candidates: int = 20
    top_k: int = 5
    use_reranker: bool = True
    min_score: float = 0.15 # below tis reranker score we answer "not found"

    llm_url: str = "http://localhost:11434/v1"
    llm_model: str = "granite4.2:3b"
    llm_timeout: float = 60.0

    kafka_servers: str = "" # empty = no Kafka: ingest in a background task of the API
    max_attempts: int = 3

    questions_per_minutes: int = 20
    logins_per_minutes: int = 10

settings = Settings()