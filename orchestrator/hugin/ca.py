import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


class InternalCA:
    def __init__(self, key_path: str | Path, cert_path: str | Path, password: bytes):
        if not password:
            raise ValueError("a password is required to protect the CA private key")
        self.key_path = Path(key_path)
        self.cert_path = Path(cert_path)
        self.password = password
        self.ca_key = self._load_or_create_key()
        self.ca_cert = self._load_or_create_cert()

    def _load_or_create_key(self):
        if self.key_path.exists():
            return serialization.load_pem_private_key(
                self.key_path.read_bytes(),
                password=self.password,
            )
        key = rsa.generate_private_key(public_exponent=65537, key_size=4096)
        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        with self.key_path.open("wb") as handle:
            handle.write(
                key.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.PKCS8,
                    encryption_algorithm=serialization.BestAvailableEncryption(self.password),
                )
            )
        os.chmod(self.key_path, 0o600)
        return key

    def _load_or_create_cert(self) -> x509.Certificate:
        if self.cert_path.exists():
            return x509.load_pem_x509_certificate(self.cert_path.read_bytes())
        subject = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, "Hugin Internal CA")]
        )
        now = datetime.now(timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(subject)
            .public_key(self.ca_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(self.ca_key.public_key()),
                critical=False,
            )
            .sign(self.ca_key, hashes.SHA256())
        )
        self.cert_path.parent.mkdir(parents=True, exist_ok=True)
        self.cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        return cert

    def issue_worker_certificate(
        self,
        task_id: str,
        sids: list[str],
    ) -> tuple[bytes, bytes]:
        if not sids:
            raise ValueError("worker certificate requires at least one scope SID")
        worker_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        now = datetime.now(timezone.utc)
        san = x509.SubjectAlternativeName(
            [x509.UniformResourceIdentifier(f"scope://{sid}") for sid in sids]
        )
        cert = (
            x509.CertificateBuilder()
            .subject_name(
                x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"worker-{task_id}")])
            )
            .issuer_name(self.ca_cert.subject)
            .public_key(worker_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(minutes=60))
            .add_extension(san, critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(
                x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]),
                critical=False,
            )
            .sign(self.ca_key, hashes.SHA256())
        )
        key_pem = worker_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        return cert.public_bytes(serialization.Encoding.PEM), key_pem
