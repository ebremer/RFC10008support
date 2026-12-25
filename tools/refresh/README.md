# Refresh scripts

Scripts for the weekly refresh of the tracker. They check every linked issue, PR
and discussion, find new releases and new QUERY work, refresh star counts, and
apply the README edits. None of them needs `gh` or a token. GitHub's REST API
allows 60 unauthenticated requests an hour, so everything except search uses
quota-free channels: saved github.com pages, Atom feeds, `branch_commits`,
raw.githubusercontent.com and ungh.cc.

Run them with `python -I -X utf8` (`-I` ignores `PYTHONIOENCODING`, so pass
`-X utf8` for output on Windows). Each script prints its usage when run without
the arguments it needs.

Inputs, outputs and the saved pages (about 150 MB) go to `tools/refresh/work/`,
which is git-ignored. Set `REFRESH_WORK` to use another directory. Reusing the
directory keeps the page cache, but `states.py` refetches every tracked page on
each run anyway.

## Workflow

`SINCE` is the last refresh (from the README header). Use a day earlier for
the searches, so nothing near the boundary is missed.

1. **Parse the README.** `extract.py` writes `rows.json`, `urls.json` and `repos.json`.
2. **Fetch.** These take a few minutes and do not depend on each other, so run
   all three at the same time, in the background: `states.py` (every item page,
   about 2 min), `releases.py` (both Atom feeds of every repo) and `stars.py`.
   Start the searches of step 6 then too. They share one rate limit, so run
   those one after another.
3. **State changes.** `compare.py SINCE` lists items whose state no longer
   matches the README, and every item with activity since `SINCE`. Read each
   one with `peek.py -q SINCE item…`. When `peek.py` shows activity but no
   event, `rawpeek.py` shows what it was (usually a mention from another repo).
   Use `disc.py` for discussions and `summ.py -n 1500` for descriptions.
4. **Releases.** `newrel.py SINCE` lists every release and tag since the last
   refresh. Check each against its row's "shipped without", "carried in" and
   "latest" claims, and read every line, including those marked
   `name-in-README`. `relgrep.py SINCE repo…` shows QUERY mentions in release
   notes.
5. **Is a merge released?** `intags.py` lists the tags that contain each merged
   PR, and `firstrel.py intags.json item…` sorts them by version, with dates.
   Use `tagdate.py owner/repo:tag…` for exact dates. When `intags.py` finds no
   tag, or no sha, `rawgrep.py PATTERN repo path tag…` greps the changed file at
   each tag. Run this over every row whose status still says "Merged", not
   only over this week's merges (see the gotcha on stale statuses).
6. **Discovery.**
   - Run `search.py SINCE created` and, a minute later, `search.py SINCE updated`,
     then `showsearch.py --cand search_created.json search_updated.json`. Each
     search pages through every phrase's results, so it takes several minutes;
     run it in the background.
   - `repo_search.py SINCE` sweeps every tracked repo plus `extra_repos.txt`.
   - Read the candidates with `summ.py`. `states.py cand.json cand_states.json`
     followed by `intags.py cand_states.json` gives their merge and tag status.
   - `stars.py owner/repo…` writes `extra_stars.json` for new rows.
   - Add any new repo worth watching to `extra_repos.txt`.
7. **Edit.** Write the edits file (format in `apply_edits.py`) and run
   `apply_edits.py EDITS.py`. Then run `stars_sort.py extra_stars.json`, which
   writes the counts, sorts each ★ table and reports any row whose cell count is
   wrong. `python tools/build_site.py --out <scratch dir>` validates the result.
8. **Commit and publish.** Commit `README.md` alone first, as "Refresh
   adoption status to day +N (YYYY-MM-DD)". The adoption curve is read from the
   README's git history, so the rebuild must come after that commit. Then run
   `python tools/build_site.py`, commit `docs/` as "Rebuild site from README
   (<short sha>)", and push both commits together. CI checks that `docs/`
   matches the rebuild. It has read-only access.

## Gotchas

- **Phrase searches overflow.** GitHub search ignores case, so "QUERY request",
  "HTTP QUERY" and "QUERY method" match hundreds of database titles a week.
  `search.py` used to keep only the first 100 hits of each phrase, and Ohkami's
  QUERY issue (closed at +151) was missed that way until +167. It now pages
  through all of them. The API also stops at 1000 results per query: at +178
  "QUERY request" matched 1,131 titles updated in one week, so the oldest 131
  were dropped. `search.py` now splits any date window over 1000 in two.
- **Search finds the obvious, not everything.** Title phrases alone missed whole
  projects (Netty, Angular, Puma, Quarkus and about 30 more), which is why
  `repo_search.py` exists. Repos whose titles say "query" all the time
  (ClickHouse, Quarkus, Prometheus, Trino, Loki) fill a group's results; they
  are left out of the sweep, so search them with exact phrases instead.
- **Atom feeds hold about 10 entries.** Busy repos can push a release out of
  the feed between refreshes. Releases that were only tags, or that fell
  between refreshes, have been missed before (hapi v21.4.11, Tornado 6.6.0).
  Next.js canaries fill its whole feed, so v16.5.2 and v16.5.3 never showed up
  at +191. For npm packages, `registry.npmjs.org/<package>` lists every version
  with its date (`time`) and the stable one (`dist-tags.latest`).
- **`branch_commits` has blind spots.** Some shas get no tags even though the
  change shipped (Netty's 4.1 backport, Apache HttpClient #852, Swoole #6256,
  which shipped in v6.1.11 and v6.2.4). Newer PR pages expose no merge sha at
  all, only `mergedTime` (Kiota, VueUse, Scalar). In both cases, use `rawgrep.py`.
- **A grep that finds nothing may be looking in the wrong file.** At +191 the
  method list of Nitro's route scanner was gone from the file its QUERY PR had
  changed. It had moved to another file, and the release did have QUERY. Look
  for where the code went, or check the docs and tests at that tag, before
  calling a release QUERY-free.
- **A dependency bump can settle a row without a mention of QUERY.** kgateway's
  row waited on Envoy 1.40. Its `main` moved there at +146 in a plain version
  bump, and the row was wrong until +191. When a row waits on a dependency,
  check the pinned version at each refresh.
- **Release dates.** The Atom `<updated>` field can be an edit time, so use
  `tagdate.py`. Some projects tag well before the real release. The .NET GA
  date is in `release-notes/<ver>/releases.json` in dotnet/core. PHP's is at
  `php.net/releases/index.php?json&version=8.6`.
- **Issue open dates.** The first `createdAt` on an issue page is not always the
  issue's own. Take `created_at` from `api.github.com/repos/{o}/{r}/issues/{n}`
  (one core API call).
- **Activity times are noisy.** The times on a page include CI runs, bot comments,
  force-pushes and mentions from other repos. A merged PR showing recent
  activity has usually just been mentioned somewhere else.
- **Read the whole timeline of a new item.** `peek.py SINCE` shows only what
  came after the last refresh. A reply posted the day an item was added can
  fall between two windows: Plug #1341 had a maintainer answer the day it was
  filed (+146), and the row said "No reply yet" until +167. When you add an
  item, peek it with an early SINCE.
- **`compare.py` missed drafts and plain states.** Until +178 it ignored links
  claimed as "— draft" and pages whose status is a plain `open`/`closed` (some
  issue pages carry nothing else). Traffic Server's cache PR #14031 merged and
  openapi-processor-spring #524 closed that week without being flagged; both
  showed up only in the activity list.
- **`compare.py` reads only the state after a link.** A state given in the notes
  ("a bot closed it unmerged") is never checked. Frappe's v16 backport #48125
  was linked only in the notes as closed at +167; a maintainer reopened and
  merged it at +169, and it showed up only in the activity list. Read every
  item in that list, and when a note says something closed, link it with its
  state (`— closed`) so the next refresh compares it.
- **"Merged" statuses go stale.** A row marked "✅ Merged" is not rechecked
  unless its PR shows activity. At +178 `intags.py` showed that Wolverine's
  QUERY attribute had shipped in V6.17.0 (+23) and ntex's in v3.12.0 (+44),
  both listed as merged only for months. `firstrel.py` also sorted pre-releases
  wrongly until +178 ("BETA1" read as a fourth version number, so v7.4.0-BETA1
  came after v7.4.0), which could misdate a first release.
- **Work that predates the tracker is invisible to the sweeps.** Searches only
  look back to the last refresh. Symfony's server side (QUERY in HttpFoundation
  and HttpCache, shipped in 7.4.0 at −201) had no row until +178, when an
  HttpCache fix showed up in the release notes. When a release note names QUERY
  for a stack whose row covers only part of it, search that repo with no date
  limit (`repo:o/r QUERY in:title`).
- **Linked items can vanish.** `states.py` reports code 404 for a PR or issue
  that no longer exists (elysiajs/eden#277 by +167; the API returned 404 too,
  and the cross-reference on the linked issue was gone). Drop the link and say
  so in the row.
- **Go PRs are Gerrit mirrors.** gopherbot closes the GitHub PR when its CL is
  abandoned, and the GitHub page does not say why. The Gerrit REST API does,
  with no quota: `go-review.googlesource.com/changes/<CL>/detail?o=MESSAGES`
  (drop the `)]}'` first line before parsing the JSON).
- **Who said it matters.** The README separates maintainers, collaborators,
  contributors and users. Issue comments carry `authorAssociation`, and
  discussion text shows "Collaborator" or "Member" badges.
