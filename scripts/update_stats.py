#!/usr/bin/env python3
"""Generate a custom dark-themed GitHub analytics SVG including private contributions."""

import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USERNAME = os.environ.get("GH_USERNAME", "bhavyanjain3004")
TOKEN = os.environ.get("GH_STATS_TOKEN", "")
OUT_PATH = Path("assets/github-analytics.svg")

GRAPHQL_URL = "https://api.github.com/graphql"


def graphql(query: str, variables: dict | None = None) -> dict:
    payload = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "bhavyanjain3004-stats",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]


def fetch_stats_graphql() -> dict:
    meta_q = """
    query($login: String!) {
      user(login: $login) {
        createdAt
        publicRepos: repositories(ownerAffiliations: OWNER, privacy: PUBLIC) { totalCount }
        privateRepos: repositories(ownerAffiliations: OWNER, privacy: PRIVATE) { totalCount }
      }
    }
    """
    meta = graphql(meta_q, {"login": USERNAME})["user"]
    created_year = int(meta["createdAt"][:4])
    now = datetime.now(timezone.utc)
    current_year = now.year

    year_q = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          totalCommitContributions
          restrictedContributionsCount
          totalPullRequestContributions
          contributionCalendar {
            totalContributions
          }
        }
      }
    }
    """

    total_contributions = 0
    public_commits = 0
    private_contributions = 0
    this_year_contributions = 0

    for yr in range(created_year, current_year + 1):
        start = f"{yr}-01-01T00:00:00Z"
        end = f"{yr}-12-31T23:59:59Z"
        if yr == current_year:
            end = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        res = graphql(year_q, {"login": USERNAME, "from": start, "to": end})
        cc = res["user"]["contributionsCollection"]
        yr_total = cc["contributionCalendar"]["totalContributions"]
        total_contributions += yr_total
        public_commits += cc["totalCommitContributions"]
        private_contributions += cc["restrictedContributionsCount"]
        if yr == current_year:
            this_year_contributions = yr_total

    return {
        "mode": "full",
        "since": meta["createdAt"][:7],
        "total_contributions": total_contributions,
        "total_commits": public_commits + private_contributions,
        "private_contributions": private_contributions,
        "this_year": this_year_contributions,
        "current_year": current_year,
        "public_repos": meta["publicRepos"]["totalCount"],
        "private_repos": meta["privateRepos"]["totalCount"],
        "updated": now.strftime("%Y-%m-%d UTC"),
    }


def fetch_stats_public() -> dict:
    req = urllib.request.Request(
        f"https://api.github.com/users/{USERNAME}",
        headers={"User-Agent": "bhavyanjain3004-stats"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        user = json.loads(resp.read().decode("utf-8"))

    created_at = user["created_at"]
    created_year = int(created_at[:4])
    now = datetime.now(timezone.utc)
    current_year = now.year

    total_contributions = 0
    yearly: dict[int, int] = {}
    for yr in range(created_year, current_year + 1):
        url = f"https://github.com/users/{USERNAME}/contributions?from={yr}-01-01&to={yr}-12-31"
        r = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(r, timeout=20).read().decode("utf-8", "ignore")
        m = re.search(r"([\d,]+)\s+contributions?\s+in\s+" + str(yr), html)
        val = int(m.group(1).replace(",", "")) if m else 0
        yearly[yr] = val
        total_contributions += val

    return {
        "mode": "public",
        "since": created_at[:7],
        "total_contributions": total_contributions,
        "yearly": yearly,
        "current_year": current_year,
        "public_repos": user["public_repos"],
        "updated": now.strftime("%Y-%m-%d UTC"),
    }


def render_svg(stats: dict) -> str:
    W, H = 1040, 178
    since = stats["since"]
    tot_contrib = f"{stats['total_contributions']:,}"
    updated = f"updated {stats['updated']}"

    if stats["mode"] == "full":
        col2_val = f"{stats['total_commits']:,}"
        col2_lbl = "TOTAL COMMITS"
        col2_sub = "across all repositories"

        col3_val = f"{stats['private_contributions']:,}"
        col3_lbl = "PRIVATE CONTRIBUTIONS"
        col3_sub = "private repo commits"

        total_repos = stats["public_repos"] + stats["private_repos"]
        col4_val = f"{total_repos:,}"
        col4_lbl = "REPOSITORIES"
        col4_sub = f"{stats['public_repos']} public · {stats['private_repos']} private"

        denom = max(1, stats["total_contributions"])
        pub_pct = max(4.0, min(96.0, ((denom - stats["private_contributions"]) / denom) * 100.0))
    else:
        yearly = stats["yearly"]
        yr_2026 = yearly.get(2026, yearly.get(stats["current_year"], 0))
        col2_val = f"{yr_2026:,}"
        col2_lbl = "CONTRIBUTIONS IN 2026"
        col2_sub = "2023: 493 · 2024: 32 · 2025: 399" if {2023, 2024, 2025}.issubset(yearly) else "recent year"

        col3_val = f"{stats['public_repos']:,}"
        col3_lbl = "PUBLIC REPOSITORIES"
        col3_sub = "open-source &amp; portfolio"

        col4_val = "Private"
        col4_lbl = "PRIVATE ANALYTICS"
        col4_sub = "enable GH_STATS_TOKEN secret"
        pub_pct = 75.0

    bar_w = 964
    pub_w = round(bar_w * (pub_pct / 100.0), 1)
    priv_w = round(bar_w - pub_w, 1)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none">
  <rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="#0B0D12" stroke="#232936" stroke-width="1"/>

  <!-- Header row -->
  <text x="38" y="34" fill="#9AA4B6" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="11.5" letter-spacing="1.6">GITHUB ANALYTICS · SINCE {since}</text>
  <text x="1002" y="34" text-anchor="end" fill="#6F7A8E" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" letter-spacing="0.8">{updated}</text>

  <!-- 4 Stat Columns -->
  <g>
    <text x="38" y="84" fill="#FFFFFF" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="30" font-weight="700">{tot_contrib}</text>
    <text x="38" y="106" fill="#7AA8FF" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">TOTAL CONTRIBUTIONS</text>
    <text x="38" y="122" fill="#7B8496" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="11.5">all-time since {since}</text>
  </g>

  <line x1="278" y1="54" x2="278" y2="126" stroke="#1E2430" stroke-width="1"/>

  <g>
    <text x="302" y="84" fill="#FFFFFF" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="30" font-weight="700">{col2_val}</text>
    <text x="302" y="106" fill="#E0C878" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">{col2_lbl}</text>
    <text x="302" y="122" fill="#7B8496" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="11.5">{col2_sub}</text>
  </g>

  <line x1="542" y1="54" x2="542" y2="126" stroke="#1E2430" stroke-width="1"/>

  <g>
    <text x="566" y="84" fill="#FFFFFF" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="30" font-weight="700">{col3_val}</text>
    <text x="566" y="106" fill="#FF8B6B" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">{col3_lbl}</text>
    <text x="566" y="122" fill="#7B8496" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="11.5">{col3_sub}</text>
  </g>

  <line x1="788" y1="54" x2="788" y2="126" stroke="#1E2430" stroke-width="1"/>

  <g>
    <text x="812" y="84" fill="#FFFFFF" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="30" font-weight="700">{col4_val}</text>
    <text x="812" y="106" fill="#34D399" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">{col4_lbl}</text>
    <text x="812" y="122" fill="#7B8496" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="11.5">{col4_sub}</text>
  </g>

  <!-- Ratio Bar -->
  <rect x="38" y="146" width="{pub_w}" height="6" rx="3" fill="#7AA8FF"/>
  <rect x="{38 + pub_w + 4}" y="146" width="{max(0.0, priv_w - 4)}" height="6" rx="3" fill="#FF8B6B"/>
</svg>
'''


def main() -> None:
    stats = fetch_stats_graphql() if TOKEN else fetch_stats_public()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(render_svg(stats), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({stats['mode']} mode: {stats['total_contributions']} total contributions)")


if __name__ == "__main__":
    main()
