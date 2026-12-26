import hashlib
import hmac
import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from fido2.server import Fido2Server
from fido2.webauthn import PublicKeyCredentialRpEntity


@dataclass
class NonceRecord:
    nonce_id: str
    scope_request_id: str
    server_nonce: str
    content_hash: str
    expiry: int
    consumed: bool = False


class NonceStore(Protocol):
    def insert(self, record: NonceRecord) -> None: ...
    def lock(self, nonce_id: str) -> NonceRecord | None: ...
    def mark_consumed(self, nonce_id: str) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...


class InMemoryNonceStore:
    def __init__(self):
        self.records: dict[str, NonceRecord] = {}

    def insert(self, record: NonceRecord) -> None:
        self.records[record.nonce_id] = record

    def lock(self, nonce_id: str) -> NonceRecord | None:
        return self.records.get(nonce_id)

    def mark_consumed(self, nonce_id: str) -> None:
        self.records[nonce_id].consumed = True

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass


class PostgresNonceStore:
    def __init__(self, connection):
        self.connection = connection

    def insert(self, record: NonceRecord) -> None:
        self.connection.execute(
            """
            INSERT INTO pending_nonces (
                nonce_id, scope_request_id, server_nonce, content_hash, expiry, consumed
            ) VALUES (%s, %s, %s, %s, %s, FALSE)
            """,
            (
                record.nonce_id,
                record.scope_request_id,
                record.server_nonce,
                record.content_hash,
                datetime.fromtimestamp(record.expiry, timezone.utc),
            ),
        )

    def lock(self, nonce_id: str) -> NonceRecord | None:
        row = self.connection.execute(
            """
            SELECT nonce_id, scope_request_id, server_nonce, content_hash, expiry, consumed
            FROM pending_nonces
            WHERE nonce_id = %s
            FOR UPDATE
            """,
            (nonce_id,),
        ).fetchone()
        if row is None:
            return None
        expiry = row[4]
        if isinstance(expiry, datetime):
            expiry = int(expiry.timestamp())
        return NonceRecord(
            nonce_id=str(row[0]),
            scope_request_id=str(row[1]),
            server_nonce=row[2],
            content_hash=row[3],
            expiry=int(expiry),
            consumed=bool(row[5]),
        )

    def mark_consumed(self, nonce_id: str) -> None:
        self.connection.execute(
            "UPDATE pending_nonces SET consumed = TRUE, consumed_at = NOW() WHERE nonce_id = %s",
            (nonce_id,),
        )

    def commit(self) -> None:
        self.connection.commit()

    def rollback(self) -> None:
        self.connection.rollback()


def make_fido_server(rp_id: str) -> Fido2Server:
    return Fido2Server(PublicKeyCredentialRpEntity(name="Hugin", id=rp_id))


def canonical_scope_request(scope_request: dict) -> str:
    selected = {key: scope_request[key] for key in ("sid", "target", "reason")}
    if "port" in scope_request:
        selected["port"] = scope_request["port"]
    return json.dumps(selected, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_content_hash(record: NonceRecord, scope_request: dict) -> str:
    payload = (
        f"{canonical_scope_request(scope_request)}|"
        f"{record.server_nonce}|{record.expiry}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def generate_approval_challenge(
    store: NonceStore,
    scope_request: dict,
    fido_server: Fido2Server,
    stored_credential,
    ttl_seconds: int = 300,
) -> dict:
    expiry = int(datetime.now(timezone.utc).timestamp()) + ttl_seconds
    record = NonceRecord(
        nonce_id=str(uuid.uuid4()),
        scope_request_id=str(scope_request["sid"]),
        server_nonce=secrets.token_hex(32),
        content_hash="",
        expiry=expiry,
    )
    record.content_hash = compute_content_hash(record, scope_request)
    challenge = bytes.fromhex(record.content_hash)
    options, _ = fido_server.authenticate_begin(
        credentials=[stored_credential],
        challenge=challenge,
    )
    store.insert(record)
    store.commit()
    request_options = options.to_dict() if hasattr(options, "to_dict") else options
    return {
        "nonce_id": record.nonce_id,
        "challenge": record.content_hash,
        "expiry": record.expiry,
        "request_options": request_options,
    }


def verify_approval(
    store: NonceStore,
    nonce_id: str,
    webauthn_response: dict,
    scope_request: dict,
    fido_server: Fido2Server,
    stored_credential,
) -> bool:
    try:
        record = store.lock(nonce_id)
        if record is None or record.consumed:
            store.rollback()
            return False
        if int(datetime.now(timezone.utc).timestamp()) > record.expiry:
            store.rollback()
            return False
        expected_hash = compute_content_hash(record, scope_request)
        if not hmac.compare_digest(expected_hash, record.content_hash):
            store.rollback()
            return False
        challenge = bytes.fromhex(record.content_hash)
        _, state = fido_server.authenticate_begin(
            credentials=[stored_credential],
            challenge=challenge,
        )
        fido_server.authenticate_complete(
            state,
            credentials=[stored_credential],
            response=webauthn_response,
        )
        store.mark_consumed(nonce_id)
        store.commit()
        return True
    except Exception:
        store.rollback()
        return False
