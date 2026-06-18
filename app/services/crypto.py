import base64
import hashlib
from pathlib import Path

from cryptography.fernet import Fernet

from app.core.config import get_settings


class CryptoService:
    def __init__(self) -> None:
        settings = get_settings()
        secret = settings.secret_key.strip()
        if not secret:
            key_path = Path(__file__).resolve().parents[2] / "data" / "master.key"
            key_path.parent.mkdir(parents=True, exist_ok=True)
            if key_path.exists():
                secret = key_path.read_text(encoding="utf-8").strip()
            else:
                secret = Fernet.generate_key().decode("utf-8")
                key_path.write_text(secret, encoding="utf-8")
        digest = hashlib.sha256(secret.encode("utf-8")).digest()
        key = base64.urlsafe_b64encode(digest)
        self.fernet = Fernet(key)

    def encrypt(self, value: str) -> str:
        return self.fernet.encrypt(value.encode("utf-8")).decode("utf-8")

    def decrypt(self, value: str) -> str:
        return self.fernet.decrypt(value.encode("utf-8")).decode("utf-8")

