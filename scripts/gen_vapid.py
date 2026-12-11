"""웹 푸시용 VAPID 키를 만들어 .env 에 넣는다. 개인키는 화면에 출력하지 않는다.

사용: .venv\\Scripts\\python scripts/gen_vapid.py
.env 에 값이 비어 있는 `VAPID_PRIVATE_KEY=` 줄이 있으면 그 줄을 채운다.
이미 값이 있으면 덮어쓰지 않는다.
"""
import base64
import re
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


env = Path(".env")
text = env.read_text(encoding="utf-8") if env.exists() else ""
if re.search(r"^VAPID_PRIVATE_KEY=\S+", text, re.M):
    raise SystemExit(".env 에 이미 VAPID 키가 있습니다. 덮어쓰지 않습니다.")

key = ec.generate_private_key(ec.SECP256R1())
priv = b64url(key.private_numbers().private_value.to_bytes(32, "big"))
pub = b64url(key.public_key().public_bytes(
    serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))

# 값이 빈 줄은 지우고 새 값으로 추가
text = re.sub(r"^VAPID_(PRIVATE|PUBLIC)_KEY=\s*\n?", "", text, flags=re.M)
if text and not text.endswith("\n"):
    text += "\n"
text += f"VAPID_PRIVATE_KEY={priv}\nVAPID_PUBLIC_KEY={pub}\n"
env.write_text(text, encoding="utf-8")
print(".env 에 VAPID 키를 넣었습니다 (개인키는 출력하지 않음).")
