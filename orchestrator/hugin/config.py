from pydantic import BaseModel, Field


class TierConfig(BaseModel):
    base_url: str = "http://127.0.0.1:11434/v1"
    model: str
    role: str
    min_confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    timeout_ms: int = Field(default=30_000, gt=0)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)


class RouterConfig(BaseModel):
    tier_1: TierConfig
    tier_2: TierConfig | None = None
    tier_3: TierConfig | None = None
