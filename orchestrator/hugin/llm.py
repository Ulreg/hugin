import json
from typing import Literal

import httpx
from pydantic import BaseModel, Field, model_validator

from .config import RouterConfig, TierConfig


class DuplicateTriage(BaseModel):
    decision: Literal["duplicate", "distinct", "ambiguous"]
    confidence: float = Field(ge=0.0, le=1.0)
    matched_finding_id: str | None = None

    @model_validator(mode="after")
    def require_match_for_duplicate(self) -> "DuplicateTriage":
        if self.decision == "duplicate" and not self.matched_finding_id:
            raise ValueError("matched_finding_id is required for duplicate decisions")
        return self


class ErrorTriage(BaseModel):
    error_type: Literal[
        "timeout",
        "auth_failure",
        "connection_refused",
        "parse_error",
        "other",
        "not_an_error",
    ]
    confidence: float = Field(ge=0.0, le=1.0)


class PrefilterResult(BaseModel):
    looks_like_error: bool
    confidence: float = Field(ge=0.0, le=1.0)
    error_type: Literal[
        "timeout",
        "auth_failure",
        "connection_refused",
        "parse_error",
        "other",
    ] | None = None


class OllamaClient:
    def __init__(self, timeout_ms: int = 30_000):
        self._client = httpx.Client(timeout=timeout_ms / 1000)

    def chat(
        self,
        config: TierConfig,
        messages: list[dict],
        response_schema: dict,
    ) -> dict:
        payload = {
            "model": config.model,
            "messages": messages,
            "stream": False,
            "temperature": config.temperature,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "hugin_triage",
                    "strict": True,
                    "schema": response_schema,
                },
            },
        }
        response = self._client.post(
            f"{config.base_url.rstrip('/')}/chat/completions",
            json=payload,
            timeout=config.timeout_ms / 1000,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return json.loads(content)

    def chat_completion(self, config: TierConfig, messages: list[dict]) -> str:
        payload = {
            "model": config.model,
            "messages": messages,
            "stream": False,
            "temperature": config.temperature,
        }
        response = self._client.post(
            f"{config.base_url.rstrip('/')}/chat/completions",
            json=payload,
            timeout=config.timeout_ms / 1000,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]

    def close(self) -> None:
        self._client.close()


class TierRouter:
    def __init__(self, config: RouterConfig, client: OllamaClient | None = None):
        self.config = config
        self.client = client or OllamaClient()

    def _call_validated(
        self,
        tier: TierConfig,
        system: str,
        user: str,
        schema_model: type[BaseModel],
        attempts: int = 2,
    ) -> BaseModel:
        schema = schema_model.model_json_schema()
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        last_error: Exception | None = None
        for attempt in range(attempts):
            try:
                payload = self.client.chat(tier, messages, response_schema=schema)
                return schema_model.model_validate(payload)
            except Exception as exc:
                last_error = exc
                messages.append(
                    {
                        "role": "user",
                        "content": "Invalid response. Return JSON only using the requested schema.",
                    }
                )
            if attempt + 1 >= attempts:
                break
        raise last_error or RuntimeError("LLM call failed")

    def triage_duplicate(
        self,
        raw_output: str,
        existing_findings: list[dict],
    ) -> DuplicateTriage:
        system = (
            "You are a duplicate-finding classifier. Compare the new finding with existing findings. "
            "Return only a closed-list JSON object."
        )
        user = json.dumps(
            {"new_finding": raw_output, "existing_findings": existing_findings},
            ensure_ascii=False,
        )
        if self.config.tier_2:
            try:
                result = self._call_validated(
                    self.config.tier_2,
                    system,
                    user,
                    DuplicateTriage,
                    attempts=1,
                )
                if (
                    result.confidence >= self.config.tier_2.min_confidence
                    and result.decision != "ambiguous"
                ):
                    return result
            except Exception:
                pass
        return self._call_validated(
            self.config.tier_1,
            system,
            user,
            DuplicateTriage,
        )

    def classify_error(self, raw_output: str) -> ErrorTriage:
        prefilter = self.prefilter_error(raw_output)
        if (
            prefilter is not None
            and self.config.tier_3 is not None
            and prefilter.confidence >= self.config.tier_3.min_confidence
            and not prefilter.looks_like_error
        ):
            return ErrorTriage(error_type="not_an_error", confidence=prefilter.confidence)

        system = "Classify the error type using only the allowed enum values. Return JSON only."
        user = json.dumps({"raw_output": raw_output}, ensure_ascii=False)
        if self.config.tier_2:
            try:
                result = self._call_validated(
                    self.config.tier_2,
                    system,
                    user,
                    ErrorTriage,
                    attempts=1,
                )
                if result.confidence >= self.config.tier_2.min_confidence and result.error_type != "other":
                    return result
            except Exception:
                pass
        return self._call_validated(
            self.config.tier_1,
            system,
            user,
            ErrorTriage,
        )

    def prefilter_error(self, raw_output: str) -> PrefilterResult | None:
        if not self.config.tier_3:
            return None
        system = "Decide whether the output looks like an error at all. Return JSON only."
        user = json.dumps({"raw_output": raw_output}, ensure_ascii=False)
        try:
            return self._call_validated(
                self.config.tier_3,
                system,
                user,
                PrefilterResult,
                attempts=1,
            )
        except Exception:
            return None

    def close(self) -> None:
        self.client.close()
