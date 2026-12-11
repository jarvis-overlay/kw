import re
from typing import Optional, Tuple
from urllib.parse import unquote


def parse_board_url(url: str) -> Optional[Tuple[str, str]]:
    """카페 게시판 주소에서 (카페 ID, 게시판 ID)를 뽑는다. 못 찾으면 None."""
    u = unquote((url or "").strip())
    club = re.search(r"/cafes/(\d+)", u) or re.search(r"clubid=(\d+)", u)
    menu = re.search(r"/menus/(\d+)", u) or re.search(r"menuid=(\d+)", u)
    if club and menu:
        return club.group(1), menu.group(1)
    return None
