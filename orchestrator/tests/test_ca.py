from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives import serialization

from hugin.ca import InternalCA


def test_internal_ca_signs_worker_certificate_with_scope_uris(tmp_path):
    ca = InternalCA(tmp_path / "ca.key", tmp_path / "ca.crt", password=b"test-password")
    cert_pem, key_pem = ca.issue_worker_certificate("task-1", ["scope-1", "scope-2"])
    cert = x509.load_pem_x509_certificate(cert_pem)
    ca.ca_cert.public_key().verify(
        cert.signature,
        cert.tbs_certificate_bytes,
        padding.PKCS1v15(),
        cert.signature_hash_algorithm,
    )
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert list(san.get_values_for_type(x509.UniformResourceIdentifier)) == [
        "scope://scope-1",
        "scope://scope-2",
    ]
    serialization.load_pem_private_key(key_pem, password=None)
