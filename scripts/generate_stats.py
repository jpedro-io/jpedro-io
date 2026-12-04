#!/usr/bin/env python3
"""
Generates Tokyo Night GitHub profile SVG cards directly inside ./assets/
using GitHub's official GraphQL API (zero external dependencies).
"""

import datetime
import html
import json
import math
import os
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "jpedro-io")
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
BRT = datetime.timezone(datetime.timedelta(hours=-3))
FONT_STACK = "'Segoe UI', Ubuntu, -apple-system, BlinkMacSystemFont, 'DejaVu Sans', sans-serif"

FALLBACK_LANG_COLORS = {
    "Python": "#3572A5",
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Java": "#b07219",
    "Dockerfile": "#384d54",
    "Shell": "#89e051",
}


def graphql(query: str, variables: dict = None) -> dict:
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN environment variable is required.")
    payload = {"query": query}
    if variables:
        payload["variables"] = variables
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "jpedro-io-profile-stats",
        },
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if "errors" in body:
        raise RuntimeError(f"GraphQL error: {body['errors']}")
    return body["data"]


def fetch_all_data():
    base_query = """
    query($login: String!) {
      user(login: $login) {
        name
        login
        createdAt
        followers { totalCount }
        pullRequests { totalCount }
        issues { totalCount }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
          totalCount
          nodes {
            name
            stargazerCount
            forkCount
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name color }
              }
            }
          }
        }
      }
    }
    """
    user = graphql(base_query, {"login": USERNAME})["user"]
    created_dt = datetime.datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    now_brt = datetime.datetime.now(BRT)
    start_year = created_dt.year
    end_year = now_brt.year

    year_aliases = []
    for y in range(start_year, end_year + 1):
        start_iso = f"{y}-01-01T00:00:00Z"
        end_iso = f"{y}-12-31T23:59:59Z"
        year_aliases.append(
            f'''y{y}: contributionsCollection(from: "{start_iso}", to: "{end_iso}") {{
              totalCommitContributions
              restrictedContributionsCount
              contributionCalendar {{
                totalContributions
                weeks {{
                  contributionDays {{
                    date
                    contributionCount
                  }}
                }}
              }}
            }}'''
        )

    years_query = f'query($login: String!) {{ user(login: $login) {{ {" ".join(year_aliases)} }} }}'
    years_data = graphql(years_query, {"login": USERNAME})["user"]

    day_map = {}
    total_all_time = 0
    current_year_commits = 0

    for y in range(start_year, end_year + 1):
        yc = years_data[f"y{y}"]
        cal = yc["contributionCalendar"]
        total_all_time += cal["totalContributions"] + yc.get("restrictedContributionsCount", 0)
        if y == end_year:
            current_year_commits = yc["totalCommitContributions"] + yc.get("restrictedContributionsCount", 0)
        for w in cal["weeks"]:
            for d in w["contributionDays"]:
                day_map[d["date"]] = d["contributionCount"]

    return user, created_dt, now_brt, total_all_time, current_year_commits, day_map


def compute_streaks(day_map: dict, today_date: datetime.date):
    sorted_dates = sorted(day_map.keys())
    longest_streak = 0
    longest_start = None
    longest_end = None

    cur = 0
    cur_start = None
    prev_dt = None

    for ds in sorted_dates:
        dt = datetime.date.fromisoformat(ds)
        if dt > today_date:
            continue
        cnt = day_map[ds]
        if cnt > 0:
            if cur == 0 or (prev_dt and (dt - prev_dt).days > 1):
                cur = 1
                cur_start = dt
            else:
                cur += 1
            if cur >= longest_streak:
                longest_streak = cur
                longest_start = cur_start
                longest_end = dt
        else:
            cur = 0
            cur_start = None
        prev_dt = dt

    check_dt = today_date
    if day_map.get(check_dt.isoformat(), 0) == 0:
        yesterday = today_date - datetime.timedelta(days=1)
        if day_map.get(yesterday.isoformat(), 0) > 0:
            check_dt = yesterday

    current_streak = 0
    streak_end = check_dt
    streak_start = check_dt
    while day_map.get(check_dt.isoformat(), 0) > 0:
        current_streak += 1
        streak_start = check_dt
        check_dt -= datetime.timedelta(days=1)

    return {
        "current": current_streak,
        "current_start": streak_start,
        "current_end": streak_end,
        "longest": longest_streak,
        "longest_start": longest_start,
        "longest_end": longest_end,
    }


def fmt_short_date(dt: datetime.date, include_year: bool = False) -> str:
    if not dt:
        return "—"
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    base = f"{months[dt.month - 1]} {dt.day}"
    return f"{base}, {dt.year}" if include_year else base


def calculate_rank(commits: int, repos: int, stars: int, prs: int, followers: int):
    score = min(96, commits * 0.22 + stars * 2.5 + repos * 1.8 + prs * 2.0 + followers * 1.5)
    if score >= 85:
        grade = "A+"
    elif score >= 70:
        grade = "A"
    elif score >= 55:
        grade = "B+"
    elif score >= 40:
        grade = "B"
    else:
        grade = "C+"
    return grade, max(20, round(score))


def arc_path(cx: float, cy: float, r: float, pct: float) -> str:
    pct = max(1.0, min(99.5, pct))
    angle = (pct / 100.0) * 2 * math.pi - (math.pi / 2)
    x0 = cx
    y0 = cy - r
    x1 = cx + r * math.cos(angle)
    y1 = cy + r * math.sin(angle)
    large_arc = 1 if pct > 50 else 0
    return f"M {x0:.2f} {y0:.2f} A {r} {r} 0 {large_arc} 1 {x1:.2f} {y1:.2f}"


def render_github_stats_svg(user: dict, current_year: int, current_year_commits: int, total_all_time: int) -> str:
    repos = user["repositories"]["nodes"]
    total_stars = sum(r["stargazerCount"] for r in repos)
    total_repos = user["repositories"]["totalCount"]
    total_prs = user["pullRequests"]["totalCount"]
    followers = user["followers"]["totalCount"]
    display_name = html.escape(user.get("name") or USERNAME)

    grade, pct = calculate_rank(total_all_time, total_repos, total_stars, total_prs, followers)
    ring_d = arc_path(368, 106, 40, pct)

    rows = [
        ("Total Stars Earned:", str(total_stars), '<polygon points="8,1 10.2,5.5 15.2,6.2 11.6,9.7 12.4,14.7 8,12.3 3.6,14.7 4.4,9.7 0.8,6.2 5.8,5.5" fill="#38bdae"/>'),
        (f"Total Commits ({current_year}):", str(current_year_commits), '<rect x="0.5" y="7" width="15" height="2.2" rx="1" fill="#38bdae"/><circle cx="8" cy="8.1" r="4.5" fill="#38bdae"/><circle cx="8" cy="8.1" r="2.1" fill="#1a1b27"/>'),
        ("Total Contributions:", str(total_all_time), '<rect x="1" y="9" width="3.2" height="6" rx="1" fill="#38bdae"/><rect x="6.4" y="5" width="3.2" height="10" rx="1" fill="#38bdae"/><rect x="11.8" y="1.5" width="3.2" height="13.5" rx="1" fill="#38bdae"/>'),
        ("Public Repositories:", str(total_repos), '<rect x="2" y="1" width="12" height="14" rx="2" fill="#38bdae"/><rect x="4" y="3" width="8" height="10" rx="1" fill="#1a1b27"/><rect x="5.5" y="5" width="5" height="1.8" rx="0.8" fill="#38bdae"/><rect x="5.5" y="8.2" width="3.5" height="1.8" rx="0.8" fill="#38bdae"/>'),
        ("Total PRs & Issues:", str(total_prs + user["issues"]["totalCount"]), '<circle cx="8" cy="8" r="6.5" fill="#38bdae"/><circle cx="8" cy="8" r="4.3" fill="#1a1b27"/><rect x="7.1" y="4.8" width="1.8" height="4" rx="0.8" fill="#38bdae"/><circle cx="8" cy="10.8" r="1.1" fill="#38bdae"/>'),
    ]

    rows_svg = []
    for idx, (label, val, icon_markup) in enumerate(rows):
        y = 63 + idx * 25
        rows_svg.append(f'''
  <g transform="translate(25, {y})">
    <g transform="translate(0, -12)">{icon_markup}</g>
    <text x="26" y="0" fill="#a9b1d6" font-size="13.5" font-weight="600">{html.escape(label)}</text>
    <text x="235" y="0" fill="#c0caf5" font-size="13.5" font-weight="700">{html.escape(val)}</text>
  </g>''')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="455" height="195" viewBox="0 0 455 195" font-family="{FONT_STACK}">
  <rect x="0.5" y="0.5" width="454" height="194" rx="9.5" fill="#1a1b27" stroke="#292e42" stroke-width="1"/>
  <text x="25" y="34" fill="#70a5fd" font-size="17" font-weight="700">{display_name}'s GitHub Stats</text>
  {''.join(rows_svg)}
  <circle cx="368" cy="106" r="43" fill="#292e42"/><circle cx="368" cy="106" r="36.5" fill="#1a1b27"/><path d="{ring_d}" fill="none" stroke="#bf91f3" stroke-width="6.5" stroke-linecap="round"/>
  <text x="368" y="114" text-anchor="middle" fill="#70a5fd" font-size="22" font-weight="800">{grade}</text>
</svg>
'''


def render_top_langs_svg(user: dict) -> str:
    lang_totals = {}
    lang_colors = {}

    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            size = edge["size"]
            color = edge["node"].get("color") or FALLBACK_LANG_COLORS.get(name, "#7aa2f7")
            lang_totals[name] = lang_totals.get(name, 0) + size
            lang_colors[name] = color

    all_sorted = sorted(lang_totals.items(), key=lambda kv: kv[1], reverse=True)
    grand_total = sum(sz for _, sz in all_sorted) or 1

    # Filter out <0.1% noise if we already have at least 4 main languages
    filtered = [(n, s) for n, s in all_sorted if (s / grand_total) * 100 >= 0.1]
    top = (filtered if len(filtered) >= 4 else all_sorted)[:8]
    total_bytes = sum(sz for _, sz in top) or 1

    bar_x = 25
    bar_w = 325
    cur_x = bar_x
    bar_rects = []
    for idx, (name, sz) in enumerate(top):
        frac = sz / total_bytes
        w = bar_w * frac if idx < len(top) - 1 else max(0.0, (bar_x + bar_w) - cur_x)
        bar_rects.append(
            f'<rect x="{cur_x:.2f}" y="54" width="{max(w, 2.0):.2f}" height="10" fill="{lang_colors[name]}"/>'
        )
        cur_x += w

    legend_items = []
    for idx, (name, sz) in enumerate(top):
        pct = (sz / total_bytes) * 100
        pct_str = f"{pct:.1f}%" if pct >= 0.1 else "<0.1%"
        col = idx % 2
        row = idx // 2
        lx = 25 + col * 165
        ly = 92 + row * 27
        legend_items.append(f'''
  <g transform="translate({lx}, {ly})">
    <circle cx="5" cy="-4" r="5" fill="{lang_colors[name]}"/>
    <text x="16" y="0" fill="#c0caf5" font-size="12.5" font-weight="600">{html.escape(name)}</text>
    <text x="148" y="0" text-anchor="end" fill="#7dcfff" font-size="12" font-weight="600">{pct_str}</text>
  </g>''')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="375" height="195" viewBox="0 0 375 195" font-family="{FONT_STACK}">
  <rect x="0.5" y="0.5" width="374" height="194" rx="9.5" fill="#1a1b27" stroke="#292e42" stroke-width="1"/>
  <text x="25" y="34" fill="#70a5fd" font-size="17" font-weight="700">Most Used Languages</text>
  <defs>
    <clipPath id="lang-bar-clip">
      <rect x="{bar_x}" y="54" width="{bar_w}" height="10" rx="5"/>
    </clipPath>
  </defs>
  <g clip-path="url(#lang-bar-clip)">
    {''.join(bar_rects)}
  </g>
  {''.join(legend_items)}
</svg>
'''


def render_activity_graph_svg(user: dict, day_map: dict, today_date: datetime.date) -> str:
    num_days = 31
    dates = [today_date - datetime.timedelta(days=(num_days - 1 - i)) for i in range(num_days)]
    counts = [day_map.get(d.isoformat(), 0) for d in dates]

    max_val = max(max(counts), 5)
    ceil_val = int(math.ceil(max_val / 5.0) * 5)

    left_x = 52
    right_x = 812
    top_y = 58
    bottom_y = 195
    plot_w = right_x - left_x
    plot_h = bottom_y - top_y

    pts = []
    for i, c in enumerate(counts):
        px = left_x + (i / (num_days - 1)) * plot_w
        py = bottom_y - (c / ceil_val) * plot_h
        pts.append((px, py, dates[i], c))

    line_d = "M " + " L ".join(f"{px:.1f} {py:.1f}" for px, py, _, _ in pts)
    area_d = (
        f"M {pts[0][0]:.1f} {bottom_y} "
        + " ".join(f"L {px:.1f} {py:.1f}" for px, py, _, _ in pts)
        + f" L {pts[-1][0]:.1f} {bottom_y} Z"
    )

    grid_lines = []
    for step in range(5):
        val = round(ceil_val * (step / 4))
        gy = bottom_y - (step / 4) * plot_h
        grid_lines.append(
            f'<path d="M {left_x} {gy:.1f} L {right_x} {gy:.1f}" fill="#000000" fill-opacity="0" stroke="#292e42" stroke-width="1"/>'
            f'<text x="{left_x - 10}" y="{gy + 4:.1f}" text-anchor="end" fill="#565f89" font-size="11">{val}</text>'
        )

    x_labels = []
    for i, (px, _, dt, _) in enumerate(pts):
        if i % 3 == 0 or i == num_days - 1:
            lbl = f"{dt.day:02d}/{dt.month:02d}"
            x_labels.append(
                f'<text x="{px:.1f}" y="{bottom_y + 21}" text-anchor="middle" fill="#7aa2f7" font-size="10.5">{lbl}</text>'
            )

    dots = []
    for px, py, _, c in pts:
        r = "4.2" if c > 0 else "2.8"
        col = "#bf91f3" if c > 0 else "#3b4261"
        dots.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r}" fill="{col}" stroke="#1a1b27" stroke-width="1.5"/>')
        if c >= max(8, ceil_val * 0.45):
            dots.append(
                f'<text x="{px:.1f}" y="{py - 9:.1f}" text-anchor="middle" fill="#38bdae" font-size="11" font-weight="700">{c}</text>'
            )

    display_name = html.escape(user.get("name") or USERNAME)
    total_31d = sum(counts)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="238" viewBox="0 0 840 238" font-family="{FONT_STACK}">
  <defs>
    <linearGradient id="areaGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#70a5fd" stop-opacity="0.38"/>
      <stop offset="100%" stop-color="#70a5fd" stop-opacity="0.03"/>
    </linearGradient>
  </defs>
  <rect x="0.5" y="0.5" width="839" height="237" rx="9.5" fill="#1a1b27" stroke="#292e42" stroke-width="1"/>
  <text x="26" y="34" fill="#70a5fd" font-size="16.5" font-weight="700">{display_name}'s Contribution Activity (Last 31 Days)</text>
  <text x="812" y="34" text-anchor="end" fill="#38bdae" font-size="12.5" font-weight="600">{total_31d} contributions in period</text>
  {''.join(grid_lines)}
  <path d="{area_d}" fill="#70a5fd" fill-opacity="0.20"/>
  <path d="{line_d}" fill="#000000" fill-opacity="0" stroke="#70a5fd" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
  {''.join(dots)}
  {''.join(x_labels)}
</svg>
'''


def render_streak_svg(total_all_time: int, created_dt: datetime.datetime, streaks: dict) -> str:
    created_str = f"{fmt_short_date(created_dt.date(), include_year=True)} - Present"
    cur_val = streaks["current"]
    if cur_val <= 1:
        cur_range = fmt_short_date(streaks["current_end"])
    else:
        cur_range = f"{fmt_short_date(streaks['current_start'])} - {fmt_short_date(streaks['current_end'])}"

    long_val = streaks["longest"]
    if long_val == 0:
        long_range = "—"
    elif streaks["longest_start"] == streaks["longest_end"]:
        long_range = fmt_short_date(streaks["longest_end"])
    else:
        long_range = f"{fmt_short_date(streaks['longest_start'])} - {fmt_short_date(streaks['longest_end'])}"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="520" height="195" viewBox="0 0 520 195" font-family="{FONT_STACK}">
  <rect x="0.5" y="0.5" width="519" height="194" rx="9.5" fill="#1a1b27" stroke="#292e42" stroke-width="1"/>

  <rect x="173" y="30" width="1.2" height="135" fill="#2f3549"/>
  <rect x="346" y="30" width="1.2" height="135" fill="#2f3549"/>

  <g transform="translate(86.5, 0)">
    <text x="0" y="78" text-anchor="middle" fill="#70a5fd" font-size="29" font-weight="700">{total_all_time}</text>
    <text x="0" y="114" text-anchor="middle" fill="#70a5fd" font-size="13.5" font-weight="600">Total Contributions</text>
    <text x="0" y="144" text-anchor="middle" fill="#38bdae" font-size="11.5">{html.escape(created_str)}</text>
  </g>

  <g transform="translate(260, 0)">
    <circle cx="0" cy="68" r="40.5" fill="#70a5fd"/><circle cx="0" cy="68" r="35.8" fill="#1a1b27"/>
    <circle cx="0" cy="30" r="12" fill="#1a1b27"/>
    <path transform="translate(-8, 18) scale(1.08)" fill="#bf91f3"
          d="M8.5 1.5C8.5 1.5 13 5.2 13 9.2C13 12.1 10.8 14.5 7.8 14.5C4.8 14.5 2.5 12.1 2.5 9.2C2.5 7.3 3.5 5.5 4.8 4.3C4.6 5.6 5.4 6.7 6.4 6.9C6.1 4.8 7.1 2.7 8.5 1.5Z"/>
    <text x="0" y="78" text-anchor="middle" fill="#bf91f3" font-size="28" font-weight="800">{cur_val}</text>
    <text x="0" y="132" text-anchor="middle" fill="#bf91f3" font-size="14" font-weight="700">Current Streak</text>
    <text x="0" y="156" text-anchor="middle" fill="#38bdae" font-size="11.5">{html.escape(cur_range)}</text>
  </g>

  <g transform="translate(433.5, 0)">
    <text x="0" y="78" text-anchor="middle" fill="#70a5fd" font-size="29" font-weight="700">{long_val}</text>
    <text x="0" y="114" text-anchor="middle" fill="#70a5fd" font-size="13.5" font-weight="600">Longest Streak</text>
    <text x="0" y="144" text-anchor="middle" fill="#38bdae" font-size="11.5">{html.escape(long_range)}</text>
  </g>
</svg>
'''


def main():
    user, created_dt, now_brt, total_all_time, current_year_commits, day_map = fetch_all_data()
    streaks = compute_streaks(day_map, now_brt.date())

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets_dir = os.path.join(repo_root, "assets")
    os.makedirs(assets_dir, exist_ok=True)

    files = {
        "github-stats.svg": render_github_stats_svg(user, now_brt.year, current_year_commits, total_all_time),
        "top-langs.svg": render_top_langs_svg(user),
        "activity-graph.svg": render_activity_graph_svg(user, day_map, now_brt.date()),
        "streak-stats.svg": render_streak_svg(total_all_time, created_dt, streaks),
    }

    for fname, svg_content in files.items():
        with open(os.path.join(assets_dir, fname), "w", encoding="utf-8") as f:
            f.write(svg_content)

    print(
        f"Generated 4 SVG cards in {assets_dir} | "
        f"Total={total_all_time}, Commits({now_brt.year})={current_year_commits}, "
        f"CurrentStreak={streaks['current']}, LongestStreak={streaks['longest']}"
    )


if __name__ == "__main__":
    main()
