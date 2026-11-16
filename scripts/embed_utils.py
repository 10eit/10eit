"""Embedding utilities with an on-disk JSON cache.

Design goals
------------
* A new food's embedding is computed **once**, then cached to disk.
* If every requested food is already cached, the sentence-transformers model
  is **never loaded**.  This keeps the daily GitHub Action lightweight: on a
  day when the status has not changed, rendering only reads the cache.

The cache stores the *raw* (un-normalised) model output so the pipeline stays
faithful to the model; L2 normalisation happens explicitly in the renderer,
as required by the "normalize -> PCA" step.
"""

from __future__ import annotations

import json
import os
from typing import Dict, List

# Small multilingual sentence embedding model (~120 MB, 384-dim).
# Works well for short Chinese words when prefixed with "食物：".
DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
REFERENCE_FOODS = ("西兰花", "豆腐", "草莓", "南瓜", "苹果", "蘑菇", "玉米")


def food_text(food: str) -> str:
    """Turn a bare food name into a short sentence for the encoder.

    Bare 2-3 character Chinese words can be embedded oddly, so we prefix a
    semantic hint.  Keep this stable: changing it would invalidate the cache
    semantics (existing entries remain valid because they were computed with
    the same prefix).
    """
    return f"食物：{food}"


def load_cache(path: str) -> Dict[str, list]:
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_cache(path: str, cache: Dict[str, list]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)


def get_embeddings(
    foods: List[str],
    cache_path: str,
    model_name: str = DEFAULT_MODEL,
) -> Dict[str, list]:
    """Return ``{food: embedding}`` for ``foods``, using/updating ``cache_path``.

    The model is imported and executed only when at least one food is missing
    from the cache.
    """
    cache = load_cache(cache_path)
    missing = [f for f in foods if f not in cache]
    if missing:
        # Import lazily so the daily workflow pays the (heavy) import cost
        # only when a genuinely new food shows up.
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(model_name)
        vecs = model.encode([food_text(f) for f in missing], normalize_embeddings=False)
        for food, vec in zip(missing, vecs):
            cache[food] = [float(x) for x in vec.tolist()]
        save_cache(cache_path, cache)
    return {f: cache[f] for f in foods}
