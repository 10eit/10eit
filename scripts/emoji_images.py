"""Cache GitHub's own emoji artwork, using its public emoji registry.

The renderer embeds PNG bytes in SVG, so profile images have no external asset
requests or dependence on the viewer's installed emoji font.
"""
import hashlib
import io
import json
from pathlib import Path
import urllib.request
from urllib.parse import urlparse
import emoji as emoji_lib
from PIL import Image

INDEX = Path("data/emoji_assets.json")
CACHE = Path("assets/emoji")
_registry = None


def read_url(url):
    request = urllib.request.Request(url, headers={"User-Agent": "talking-food-status"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def get_emoji_image(value):
    global _registry
    if not value:
        return None
    unicode_value = emoji_lib.emojize(value, language="alias")
    key = hashlib.sha256(unicode_value.encode()).hexdigest()[:16]
    path = CACHE / (key + ".png")
    if path.exists():
        return Image.open(path).convert("RGBA")
    index = json.loads(INDEX.read_text()) if INDEX.exists() else {}
    url = index.get(unicode_value)
    if not url:
        if _registry is None:
            _registry = json.loads(read_url("https://api.github.com/emojis"))
        alias = value.strip(":") if value.startswith(":") else emoji_lib.demojize(unicode_value, language="alias").strip(":")
        url = _registry.get(alias)
        if not url:
            code = "-".join(f"{ord(c):x}" for c in unicode_value if ord(c) != 0xfe0f)
            url = next((u for u in _registry.values() if urlparse(u).path.endswith("/" + code + ".png")), None)
        if not url:
            raise ValueError(f"No GitHub artwork for emoji {value!r}")
    # This cache should only contain GitHub's public emoji artwork.
    if urlparse(url).scheme != "https" or urlparse(url).hostname not in {"github.githubassets.com", "github.com", "assets-cdn.github.com"}:
        raise ValueError("Unexpected emoji asset host")
    raw = read_url(url)
    result = Image.open(io.BytesIO(raw)).convert("RGBA")
    CACHE.mkdir(parents=True, exist_ok=True)
    result.save(path)
    index[unicode_value] = url
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n")
    return result
