from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str | None = None
    claude_model: str = "claude-opus-5-5"
    caption_provider: str = "deepinfra"   # deepinfra | claude
    caption_model: str = "claude-opus-5-5"  # used when caption_provider=claude
    caption_images: bool = True
    caption_concurrency: int = 4

    embedding_model: str = "BAAI/bge-small-en-v1.5"

    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_collection: str = "chunks_v2"

    # Chat: which LLM writes the answer from retrieved chunks
    llm_provider: str = "deepinfra"    # deepinfra | claude
    deepinfra_api_key: str | None = None
    deepinfra_base_url: str = "https://api.deepinfra.com/v1/openai"
    deepinfra_model: str = "deepseek-ai/DeepSeek-V4-Flash-0731"
    deepinfra_max_tokens: int = 4000
    deepinfra_vision_model: str = "Qwen/Qwen3-VL-235B-A22B-Instruct"  # image captioning
    chat_effort: str = "medium"        # low | medium | high
    retrieval_k: int = 8
    max_images_per_answer: int = 3     # retrieved figures sent to Claude as real images

    data_dir: Path = Path("./data")
    max_upload_mb: int = 100
    max_docs_per_session: int = 5
    ingest_concurrency: int = 1        # documents processed at the same time
    access_code: str | None = None     # set to require a code from testers
    cors_origins: str = "http://localhost:3000"

    # Chunking
    chunk_chars: int = 1500
    chunk_overlap: int = 200
    min_image_px: int = 120          # skip icons, bullets, logos
    min_image_bytes: int = 4_000

    @property
    def assets_dir(self) -> Path:
        return self.data_dir / "assets"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def docs_dir(self) -> Path:
        return self.data_dir / "docs"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    for d in (s.assets_dir, s.uploads_dir, s.docs_dir):
        d.mkdir(parents=True, exist_ok=True)
    return s
