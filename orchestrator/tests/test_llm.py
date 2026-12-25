from hugin.config import RouterConfig, TierConfig
from hugin.llm import OllamaClient, TierRouter


class FakeClient:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def chat(self, config, messages, response_schema):
        self.calls.append(config.model)
        response = self.responses[config.model]
        if isinstance(response, Exception):
            raise response
        if isinstance(response, list):
            return response.pop(0)
        return response

    def close(self):
        pass


def make_config():
    return RouterConfig(
        tier_1=TierConfig(model="main", role="reasoning", min_confidence=0.75),
        tier_2=TierConfig(model="triage", role="triage", min_confidence=0.75),
        tier_3=TierConfig(model="tiny", role="prefilter"),
    )


def test_high_confidence_tier2_is_decisive():
    client = FakeClient(
        {
            "triage": {"decision": "duplicate", "confidence": 0.9, "matched_finding_id": "f1"},
            "main": {"decision": "distinct", "confidence": 0.99},
        }
    )
    router = TierRouter(make_config(), client=client)
    result = router.triage_duplicate("new", [{"id": "f1"}])
    assert result.decision == "duplicate"
    assert client.calls == ["triage"]


def test_low_confidence_tier2_escalates_to_tier1():
    client = FakeClient(
        {
            "triage": {"decision": "distinct", "confidence": 0.4},
            "main": {"decision": "duplicate", "confidence": 0.95, "matched_finding_id": "f1"},
        }
    )
    router = TierRouter(make_config(), client=client)
    result = router.triage_duplicate("new", [{"id": "f1"}])
    assert result.decision == "duplicate"
    assert client.calls == ["triage", "main"]


def test_tier2_failure_fails_open_to_tier1():
    client = FakeClient(
        {
            "triage": RuntimeError("unreachable"),
            "main": {"decision": "distinct", "confidence": 0.99},
        }
    )
    router = TierRouter(make_config(), client=client)
    result = router.triage_duplicate("new", [])
    assert result.decision == "distinct"
    assert client.calls == ["triage", "main"]


def test_invalid_tier1_response_is_retried():
    client = FakeClient(
        {
            "triage": RuntimeError("unreachable"),
            "main": [
                {"decision": "not-valid", "confidence": 0.9},
                {"decision": "distinct", "confidence": 0.9},
            ],
        }
    )
    router = TierRouter(make_config(), client=client)
    result = router.triage_duplicate("new", [])
    assert result.decision == "distinct"
    assert client.calls == ["triage", "main", "main"]


def test_tier3_failure_returns_none():
    client = FakeClient({"tiny": RuntimeError("unreachable")})
    router = TierRouter(make_config(), client=client)
    assert router.prefilter_error("output") is None


def test_tier3_not_an_error_skips_other_tiers():
    client = FakeClient(
        {"tiny": {"looks_like_error": False, "confidence": 0.9}}
    )
    router = TierRouter(make_config(), client=client)
    result = router.classify_error("ordinary output")
    assert result.error_type == "not_an_error"
    assert result.confidence == 0.9
    assert client.calls == ["tiny"]


def test_tier3_error_continues_to_tier2():
    client = FakeClient(
        {
            "tiny": {
                "looks_like_error": True,
                "confidence": 0.9,
                "error_type": "timeout",
            },
            "triage": {"error_type": "timeout", "confidence": 0.9},
        }
    )
    router = TierRouter(make_config(), client=client)
    result = router.classify_error("Connection timed out")
    assert result.error_type == "timeout"
    assert client.calls == ["tiny", "triage"]


def test_tier3_low_confidence_continues_to_tier2():
    client = FakeClient(
        {
            "tiny": {"looks_like_error": False, "confidence": 0.4},
            "triage": {"error_type": "timeout", "confidence": 0.9},
        }
    )
    router = TierRouter(make_config(), client=client)
    result = router.classify_error("Connection timed out")
    assert result.error_type == "timeout"
    assert client.calls == ["tiny", "triage"]


def test_ollama_client_chat_completion(monkeypatch):
    client = OllamaClient()

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "OK"}}]}

    monkeypatch.setattr(client._client, "post", lambda *args, **kwargs: FakeResponse())
    config = TierConfig(base_url="http://ollama/v1", model="test-model", role="test")
    messages = [{"role": "user", "content": "Hello"}]
    assert client.chat_completion(config, messages) == "OK"
    client.close()
