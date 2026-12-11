"""Discovery by title phrase through the search API (unauthenticated: 10 requests/min).

Runs each phrase with created:>=SINCE or updated:>=SINCE and saves the hits to
search_<field>.json; show the new ones with showsearch.py. Run "created" and
"updated" a minute apart. Title phrases alone miss whole projects, so also run
repo_search.py.

The search is case-insensitive, so phrases such as "QUERY request" match
hundreds of database titles a week. Each phrase is paged until its results
run out (at most MAXPAGES pages of 100), so a real hit is not dropped behind
the first 100. The API returns at most 1000 results per query, so a date window
holding more than that is split in two and each half searched on its own.
That takes a few minutes per run.

usage: python -I -X utf8 tools/refresh/search.py SINCE created|updated [MAXPAGES]
       SINCE = date a day before the last refresh, e.g. 2026-11-12
       MAXPAGES defaults to 10
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import API_UA, fetch, save  # noqa: E402

if len(sys.argv) < 3 or sys.argv[2] not in ("created", "updated"):
    sys.exit(__doc__)
since, field = sys.argv[1], sys.argv[2]
maxpages = int(sys.argv[3]) if len(sys.argv) > 3 else 10
TERMS = ['"RFC 10008"', '"RFC10008"', '"QUERY method"', '"HTTP QUERY"', '"QUERY verb"', '"QUERY HTTP"',
         '"method QUERY"', '"QUERY request"', '"QUERY requests"', '"rfc-10008"']
found = {}
calls = 0


def get(q, pg):
    """One search page (7 s apart, to stay under 10 requests a minute); None on error."""
    global calls
    if calls:
        time.sleep(7)
    calls += 1
    url = "https://api.github.com/search/issues?" + urllib.parse.urlencode(
        {"q": q, "sort": "updated", "order": "desc", "per_page": 100, "page": pg})
    code, _, s = fetch(url, tries=2, ua=API_UA, accept="application/vnd.github+json")
    try:
        return json.loads(s)
    except ValueError:
        print("ERR", q, "page", pg, code, file=sys.stderr)
        time.sleep(8)
        return None


def search(t, lo, hi):
    """Page through phrase t in the window lo..hi; split a window that holds more than 1000."""
    q = f"{t} in:title {field}:{lo.isoformat()}..{hi.isoformat()}"
    got, total = 0, None
    for pg in range(1, maxpages + 1):
        d = get(q, pg)
        if d is None:
            break
        total = d.get("total_count")
        if pg == 1 and (total or 0) > 1000 and hi > lo:
            mid = lo + (hi - lo) // 2
            print(t, f"{lo}..{hi}", total, "over 1000: splitting the window", file=sys.stderr)
            search(t, lo, mid)
            search(t, mid + dt.timedelta(days=1), hi)
            return
        items = d.get("items", [])
        for it in items:
            u = it["html_url"].replace("https://github.com/", "")
            found[u] = {"title": it["title"], "state": it["state"], "created": it["created_at"][:10],
                        "updated": it["updated_at"][:10], "comments": it["comments"],
                        "pr": "pull_request" in it, "term": t,
                        "repo_url": it["repository_url"].replace("https://api.github.com/repos/", "")}
        got += len(items)
        if not items or got >= min(total or 0, 1000):
            break
    warn = "  (over 1000 in one day: the rest is lost)" if (total or 0) > 1000 else ""
    print(t, f"{lo}..{hi}", total, "fetched", got, warn, file=sys.stderr)


today = dt.datetime.now(dt.timezone.utc).date()
for t in TERMS:
    search(t, dt.date.fromisoformat(since), today)
save(f"search_{field}.json", found)
print(len(found), "hits saved to", f"search_{field}.json")
