#!/usr/bin/env python3
"""Record observed status intervals (UTC, exclusive ends) and refresh the card.

Only observed changes are recorded; a missed poll never invents past statuses.
No status / unrelated status closes the active food interval. Weekly refreshes
use elapsed time, so a missed scheduled run cannot skip the refresh forever.
"""
from __future__ import annotations
import argparse
import copy
import datetime as dt
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess
import sys

UTC = dt.timezone.utc
STATUS_RE = re.compile(r"^\s*会说话的\s*(.+?)\s*$")


def parse_food(message):
    match = STATUS_RE.match(message or "")
    return match.group(1) if match else None


def instant(value):
    stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    return stamp.replace(tzinfo=UTC) if stamp.tzinfo is None else stamp.astimezone(UTC)


def load_json(path, default):
    return json.loads(Path(path).read_text()) if Path(path).exists() else default


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


class EmojiText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = ""
    def handle_data(self, data):
        self.text += data
    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.text += dict(attrs).get("alt", "")


def status_emoji(status):
    value = status.get("emoji") or ""
    if value.startswith(":"):
        parser = EmojiText()
        parser.feed(status.get("emojiHTML") or "")
        return parser.text.strip() or value
    return value


def fold_history(history, status, now):
    """Pure state transition; safe for multiple changes on the same day."""
    result = copy.deepcopy(history)
    if status and (status.get("organization") or (
        status.get("expiresAt") and instant(status["expiresAt"]) <= now
    )):
        status = None
    status = status or {}
    food = parse_food(status.get("message"))
    emoji = status_emoji(status)
    active = result[-1] if result and result[-1]["end"] is None else None
    if active and now < instant(active["start"]):
        raise ValueError("Observation precedes the active interval")
    if active and food == active["food"] and emoji == active.get("emoji", "") and status.get("message") == active["status"]:
        return result, False
    changed = False
    if active:
        active["end"] = now.isoformat()
        changed = True
    if food:
        result.append({"status": status["message"], "food": food,
                       "emoji": emoji, "emoji_shortcode": status.get("emoji"),
                       "start": now.isoformat(), "end": None,
                       "github_updated_at": status.get("updatedAt")})
        changed = True
    return result, changed


def refresh_due(state, now):
    return not state.get("rendered_at") or now - instant(state["rendered_at"]) >= dt.timedelta(days=7)


def emit(flag):
    value = "1" if flag else "0"
    print(f"SHOULD_COMMIT={value}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            out.write(f"should_commit={value}\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--current-file", required=True)
    ap.add_argument("--history", default="data/status_history.json")
    ap.add_argument("--state", default="data/render_state.json")
    ap.add_argument("--embeddings-cache", default="data/food_embeddings.json")
    ap.add_argument("--out-svg", default="assets/status_trajectory.svg")
    ap.add_argument("--out-png", default="assets/status_trajectory.png")
    ap.add_argument("--today", help="ISO date or timestamp for tests")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--check-only", action="store_true", help="Decide whether rendering is needed, without writing")
    args = ap.parse_args()
    fetched = load_json(args.current_file, {})
    now = instant(args.today or fetched["fetched_at"])
    old = load_json(args.history, [])
    history, changed = fold_history(old, fetched.get("status"), now)
    state = load_json(args.state, {})
    due = refresh_due(state, now)
    should_render = changed or due or args.force or not Path(args.out_svg).exists() or not Path(args.out_png).exists()
    if args.check_only:
        emit(should_render)
        return 0
    if not should_render:
        print("No change; skip rendering and commit")
        emit(False)
        return 0
    # Render a candidate first: failure must not overwrite the recorded history.
    candidate = Path(args.history).with_suffix(".pending.json")
    save_json(candidate, history)
    try:
        subprocess.run([sys.executable, str(Path(__file__).with_name("render_status_trajectory.py")),
                        "--history", str(candidate), "--embeddings-cache", args.embeddings_cache,
                        "--out-svg", args.out_svg, "--out-png", args.out_png,
                        "--today", now.isoformat()], check=True)
        save_json(args.history, history)
        save_json(args.state, {"rendered_at": now.isoformat(), "login": fetched.get("login")})
    finally:
        candidate.unlink(missing_ok=True)
    emit(True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
