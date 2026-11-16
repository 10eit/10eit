#!/usr/bin/env python3
"""Fetch the repository owner's current GitHub status via the GraphQL API.

No username is hard-coded.  The owner is taken from ``GITHUB_REPOSITORY_OWNER``
(set automatically inside Actions) or the ``--login`` flag.

Token
-----
Uses STATUS_PAT when configured, otherwise the Actions GITHUB_TOKEN.
If the installation token cannot read status, set STATUS_PAT with read:user.

Only the Python standard library is used here (no extra dependency for the
network call).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.github.com/graphql"
QUERY = """
query($login: String!) {
  user(login: $login) {
    status {
      message
      emoji
      emojiHTML
      createdAt
      updatedAt
      expiresAt
      organization { __typename }
    }
  }
}
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--login", default=os.environ.get("GITHUB_REPOSITORY_OWNER"))
    ap.add_argument("--out", default=None, help="write JSON here instead of stdout")
    args = ap.parse_args()

    if not args.login:
        sys.exit("error: no login provided (set GITHUB_REPOSITORY_OWNER or --login)")

    token = os.environ.get("STATUS_PAT") or os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("error: no token provided (set GITHUB_TOKEN or STATUS_PAT)")

    payload = json.dumps({"query": QUERY, "variables": {"login": args.login}}).encode()
    req = urllib.request.Request(
        API,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "talking-food-status-bot",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} from GitHub API: {e.read().decode('utf-8', 'replace')}")

    if "errors" in data:
        sys.exit(f"GraphQL errors: {json.dumps(data['errors'], ensure_ascii=False)}")

    user = (data.get("data") or {}).get("user")
    if user is None:
        sys.exit(f"error: user '{args.login}' not found")

    result = {
        "login": args.login,
        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": user.get("status"),  # may be null if the user has no status
    }
    # A token may see an organization-only status; never publish it in README.
    if result["status"] and result["status"].get("organization"):
        result["status"] = None
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
