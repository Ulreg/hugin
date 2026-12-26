from hugin.approvals import (
    InMemoryNonceStore,
    compute_content_hash,
    generate_approval_challenge,
    verify_approval,
)


class FakeOptions:
    def to_dict(self):
        return {"challenge": "test"}


class FakeFidoServer:
    def authenticate_begin(self, credentials, challenge):
        return FakeOptions(), {"challenge": challenge}

    def authenticate_complete(self, state, credentials, response):
        if response.get("valid") is not True:
            raise ValueError("invalid assertion")
        return object()


def scope_request():
    return {"sid": "scope-1", "target": "example.com", "reason": "education", "port": 443}


def test_challenge_is_bound_to_scope_request_and_single_use():
    store = InMemoryNonceStore()
    server = FakeFidoServer()
    challenge = generate_approval_challenge(store, scope_request(), server, object())
    record = store.records[challenge["nonce_id"]]
    assert compute_content_hash(record, scope_request()) == challenge["challenge"]
    assert verify_approval(
        store,
        challenge["nonce_id"],
        {"valid": True},
        scope_request(),
        server,
        object(),
    )
    assert record.consumed
    assert not verify_approval(
        store,
        challenge["nonce_id"],
        {"valid": True},
        scope_request(),
        server,
        object(),
    )


def test_tampered_scope_request_is_rejected():
    store = InMemoryNonceStore()
    server = FakeFidoServer()
    challenge = generate_approval_challenge(store, scope_request(), server, object())
    tampered = {**scope_request(), "target": "other.example"}
    assert not verify_approval(
        store,
        challenge["nonce_id"],
        {"valid": True},
        tampered,
        server,
        object(),
    )


def test_port_is_bound_to_scope_request():
    store = InMemoryNonceStore()
    server = FakeFidoServer()
    request = scope_request()
    challenge = generate_approval_challenge(store, request, server, object())
    tampered = {**request, "port": 3001}
    assert not verify_approval(
        store,
        challenge["nonce_id"],
        {"valid": True},
        tampered,
        server,
        object(),
    )


def test_invalid_webauthn_response_fails_closed():
    store = InMemoryNonceStore()
    server = FakeFidoServer()
    challenge = generate_approval_challenge(store, scope_request(), server, object())
    assert not verify_approval(
        store,
        challenge["nonce_id"],
        {"valid": False},
        scope_request(),
        server,
        object(),
    )
    assert not store.records[challenge["nonce_id"]].consumed
