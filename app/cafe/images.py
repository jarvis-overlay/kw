"""사진 검증·저장·복사·삭제. 큰 사진은 전송 오류를 줄이려고 올리기 전에 줄인다."""
import io
import os
import shutil
import uuid
from pathlib import Path
from typing import Iterable, List, Tuple

from app.core import config

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".gif"}
MAX_BYTES = 10 * 1024 * 1024
RESIZE_ABOVE = 1_500_000   # 이보다 큰 파일만 열어서 줄인다
MAX_SIDE = 2000


class ImageError(Exception):
    pass


def max_images() -> int:
    return int(os.environ.get("MAX_IMAGES", "20"))


def _optimize(data: bytes, ext: str) -> bytes:
    if ext == ".gif" or len(data) <= RESIZE_ABOVE:
        return data
    from PIL import Image, ImageOps
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    except Exception:
        raise ImageError("이미지 파일을 읽을 수 없습니다")
    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    if ext in (".jpg", ".jpeg"):
        img.convert("RGB").save(buf, "JPEG", quality=88, optimize=True)
    else:
        img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def upload_dir() -> Path:
    return Path(config.upload_dir())


def store_uploads(files: Iterable[Tuple[str, bytes]]) -> List[str]:
    """(파일이름, 내용) 목록을 검증해서 저장하고 저장된 이름 목록을 돌려준다."""
    prepared = []
    for filename, data in files:
        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_EXT:
            raise ImageError("사진은 jpg, png, gif 파일만 올릴 수 있습니다")
        if len(data) > MAX_BYTES:
            raise ImageError("사진 한 장은 10MB 이하여야 합니다")
        prepared.append((uuid.uuid4().hex + ext, _optimize(data, ext)))
    if prepared:
        upload_dir().mkdir(parents=True, exist_ok=True)
    for name, data in prepared:
        (upload_dir() / name).write_bytes(data)
    return [n for n, _ in prepared]


def copy_images(names: Iterable[str]) -> List[str]:
    """저장한 글의 사진을 게시용으로 복사한다 (게시 글을 지워도 원본이 남도록)."""
    out = []
    try:
        for n in names:
            src = upload_dir() / n
            if not src.exists():
                raise ImageError("저장된 사진 파일을 찾을 수 없습니다")
            new = uuid.uuid4().hex + src.suffix
            shutil.copyfile(src, upload_dir() / new)
            out.append(new)
    except ImageError:
        delete_images(out)
        raise
    return out


def delete_images(names: Iterable[str]) -> None:
    for n in names:
        try:
            (upload_dir() / n).unlink()
        except OSError:
            pass
