"""웹 푸시용 VAPID 키를 만들어 .env 에 추가한다. 개인키는 화면에 출력하지 않는다.

사용: .venv\\Scripts\\python scripts/gen_vapid.py
"""
import base64
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


env = Path(".env")
text = env.read_text(encoding="utf-8") if env.exists() else ""
if "VAPID_PRIVATE_KEY=" in text:
    raise SystemExit(".env 에 이미 VAPID 키가 있습니다. 덮어쓰지 않습니다.")

key = ec.generate_private_key(ec.SECP256R1())
priv = b64url(key.private_numbers().private_value.to_bytes(32, "big"))
pub = b64url(key.public_key().public_bytes(
    serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))

with env.open("a", encoding="utf-8") as f:
    if text and not text.endswith("\n"):
        f.write("\n")
    f.write(f"VAPID_PRIVATE_KEY={priv}\nVAPID_PUBLIC_KEY={pub}\n")
print(".env 에 VAPID 키를 추가했습니다 (개인키는 출력하지 않음).")
