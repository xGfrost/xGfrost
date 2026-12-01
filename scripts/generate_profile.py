"""Render local profile graphics from GitHub's public repository and contribution data."""

from __future__ import annotations

import json
import subprocess
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
USER = "xGfrost"
QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false,
      privacy: PUBLIC, orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch() -> dict:
    result = subprocess.run(
        ["gh", "api", "graphql", "-F", f"login={USER}", "-f", f"query={QUERY}"],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    if payload.get("errors") or not payload.get("data", {}).get("user"):
        raise RuntimeError(f"GitHub GraphQL returned an error: {payload.get('errors')}")
    return payload["data"]["user"]


def svg(body: str, height: int, title: str, desc: str, *, light: bool = False,
        width: int = 600) -> str:
    bg = "#FFFFFF" if light else "#161B22"
    border = "#D0D7DE" if light else "#30363D"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}" role="img" '
        'aria-labelledby="title desc">\n'
        f'<title id="title">{escape(title)}</title>\n'
        f'<desc id="desc">{escape(desc)}</desc>\n'
        f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="9" '
        f'fill="{bg}" stroke="{border}"/>\n{body}\n</svg>\n'
    )


def txt(x: int, y: int, value: str, *, size: int = 14, color: str = "#F0F6FC",
        weight: int = 400, anchor: str = "start", mono: bool = False) -> str:
    family = "ui-monospace, SFMono-Regular, Consolas, monospace" if mono else "Arial, Helvetica, sans-serif"
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-family="{family}" '
        f'font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">'
        f'{escape(value)}</text>'
    )


def write(name: str, content: str) -> None:
    (ASSETS / name).write_text(content, encoding="utf-8")


def streaks(days: list[dict]) -> tuple[int, int]:
    by_date = {date.fromisoformat(day["date"]): day["contributionCount"] for day in days}
    longest = run = 0
    for day in sorted(by_date):
        run = run + 1 if by_date[day] else 0
        longest = max(longest, run)
    last = max(by_date, default=date.today())
    if by_date.get(last, 0) == 0:
        last -= timedelta(days=1)
    current = 0
    while by_date.get(last, 0):
        current += 1
        last -= timedelta(days=1)
    return current, longest


def render_overview(repos: dict, calendar: dict) -> None:
    stars = sum(repo["stargazerCount"] for repo in repos["nodes"])
    values = [
        ("PUBLIC REPOSITORIES", repos["totalCount"]),
        ("STARS ON PUBLIC WORK", stars),
        ("CONTRIBUTIONS · 12 MO", calendar["totalContributions"]),
    ]
    body = txt(24, 34, "GITHUB OVERVIEW", size=12, color="#79C0FF", mono=True)
    for index, (label, value) in enumerate(values):
        x = 24 + index * 194
        body += txt(x, 101, f"{value:,}", size=30, weight=700)
        body += txt(x, 128, label, size=10, color="#8B949E", mono=True)
        if index < 2:
            body += f'<path d="M{x + 176} 58v76" stroke="#30363D"/>'
    write("overview.svg", svg(body, 157, "GitHub overview", "Public repositories, public stars, and contributions over the last year."))


def render_streak(days: list[dict]) -> None:
    current, longest = streaks(days)
    body = txt(24, 34, "CONTRIBUTION STREAK", size=12, color="#79C0FF", mono=True)
    for x, label, value in [(24, "CURRENT", current), (312, "LONGEST · 12 MO", longest)]:
        body += txt(x, 101, f"{value:,}", size=30, weight=700)
        body += txt(x + 55, 101, "days" if value != 1 else "day", size=14, color="#8B949E")
        body += txt(x, 128, label, size=10, color="#8B949E", mono=True)
    body += '<path d="M296 58v76" stroke="#30363D"/>'
    write("streak.svg", svg(body, 157, "Contribution streak", "Current and longest contribution streak in the past year."))


def render_languages(repos: dict) -> None:
    sizes: Counter[str] = Counter()
    for repo in repos["nodes"]:
        for edge in repo["languages"]["edges"]:
            sizes[edge["node"]["name"]] += edge["size"]
    top = sizes.most_common(5)
    total = sum(sizes.values()) or 1
    colors = ["#58A6FF", "#79C0FF", "#3D8BDA", "#A5D6FF", "#8B949E"]
    body = txt(24, 34, "MOST-USED LANGUAGES", size=12, color="#79C0FF", mono=True)
    body += txt(576, 34, "PUBLIC REPOS · BY SIZE", size=10, color="#8B949E", mono=True, anchor="end")
    for index, (language, size) in enumerate(top):
        y = 63 + index * 26
        share = size / total
        body += txt(24, y + 9, language, size=12)
        body += f'<rect x="194" y="{y}" width="310" height="10" rx="3" fill="#30363D"/>'
        body += f'<rect x="194" y="{y}" width="{max(2, round(310 * share))}" height="10" rx="3" fill="{colors[index]}"/>'
        body += txt(576, y + 9, f"{share:.1%}", size=11, color="#8B949E", anchor="end", mono=True)
    write("languages.svg", svg(body, 211, "Most-used languages", "Top five languages by byte size across public repositories."))


def render_activity(weeks: list[dict]) -> None:
    width = min(len(weeks), 53)
    start_x = 27
    start_y = 49
    pitch = 10
    colors = ["#21262D", "#0E4429", "#006D32", "#26A641", "#39D353"]
    body = txt(24, 31, "CONTRIBUTION ACTIVITY", size=12, color="#79C0FF", mono=True)
    body += txt(576, 31, "LAST 12 MONTHS", size=10, color="#8B949E", mono=True, anchor="end")
    counts = [day["contributionCount"] for week in weeks for day in week["contributionDays"]]
    max_count = max(counts, default=0)
    for col, week in enumerate(weeks[-width:]):
        for row, day in enumerate(week["contributionDays"]):
            count = day["contributionCount"]
            level = min(4, max(1, round(count / max_count * 4))) if count else 0
            body += (
                f'<rect x="{start_x + col * pitch}" y="{start_y + row * pitch}" '
                f'width="8" height="8" rx="1.5" fill="{colors[level]}">'
                f'<title>{escape(day["date"])}: {count} contributions</title></rect>'
            )
    body += txt(27, 139, "LESS", size=10, color="#8B949E", mono=True)
    for index, color in enumerate(colors):
        body += f'<rect x="68" y="130" width="8" height="8" rx="1.5" fill="{color}" transform="translate({index * 11} 0)"/>'
    body += txt(131, 139, "MORE", size=10, color="#8B949E", mono=True)
    write("activity.svg", svg(body, 158, "Contribution activity", "GitHub contribution calendar for the last year."))


def render_mobile(repos: dict, calendar: dict, days: list[dict], weeks: list[dict]) -> None:
    stars = sum(repo["stargazerCount"] for repo in repos["nodes"])
    overview = txt(20, 29, "GITHUB OVERVIEW", size=13, color="#79C0FF", mono=True)
    for x, label, value in [(20, "REPOS", repos["totalCount"]), (138, "STARS", stars),
                            (248, "CONTRIBUTIONS", calendar["totalContributions"])]:
        overview += txt(x, 82, f"{value:,}", size=28, weight=700)
        overview += txt(x, 104, label, size=10, color="#8B949E", mono=True)
    write("overview-mobile.svg", svg(overview, 126, "GitHub overview", "Public repository, star, and contribution counts.", width=360))

    current, longest = streaks(days)
    streak = txt(20, 29, "CONTRIBUTION STREAK", size=13, color="#79C0FF", mono=True)
    for x, label, value in [(20, "CURRENT", current), (188, "LONGEST · 12 MO", longest)]:
        streak += txt(x, 82, f"{value:,}", size=28, weight=700)
        streak += txt(x, 104, f"{label} · DAYS", size=10, color="#8B949E", mono=True)
    streak += '<path d="M178 50v64" stroke="#30363D"/>'
    write("streak-mobile.svg", svg(streak, 126, "Contribution streak", "Current and longest contribution streak in the past year.", width=360))

    sizes: Counter[str] = Counter()
    for repo in repos["nodes"]:
        for edge in repo["languages"]["edges"]:
            sizes[edge["node"]["name"]] += edge["size"]
    top = sizes.most_common(5)
    total = sum(sizes.values()) or 1
    colors = ["#58A6FF", "#79C0FF", "#3D8BDA", "#A5D6FF", "#8B949E"]
    languages = txt(20, 29, "MOST-USED LANGUAGES", size=13, color="#79C0FF", mono=True)
    for index, (language, size) in enumerate(top):
        y = 52 + index * 26
        share = size / total
        languages += txt(20, y + 10, language, size=12)
        languages += f'<rect x="126" y="{y}" width="155" height="10" rx="3" fill="#30363D"/>'
        languages += f'<rect x="126" y="{y}" width="{max(2, round(155 * share))}" height="10" rx="3" fill="{colors[index]}"/>'
        languages += txt(342, y + 10, f"{share:.1%}", size=11, color="#8B949E", anchor="end", mono=True)
    write("languages-mobile.svg", svg(languages, 194, "Most-used languages", "Top five languages by byte size across public repositories.", width=360))

    activity = txt(20, 29, "CONTRIBUTION ACTIVITY", size=13, color="#79C0FF", mono=True)
    levels = ["#21262D", "#0E4429", "#006D32", "#26A641", "#39D353"]
    counts = [day["contributionCount"] for week in weeks for day in week["contributionDays"]]
    max_count = max(counts, default=0)
    for col, week in enumerate(weeks[-53:]):
        for row, day in enumerate(week["contributionDays"]):
            count = day["contributionCount"]
            level = min(4, max(1, round(count / max_count * 4))) if count else 0
            activity += f'<rect x="{20 + col * 6}" y="{46 + row * 6}" width="5" height="5" rx="1" fill="{levels[level]}"/>'
    activity += txt(20, 104, "LAST 12 MONTHS · EACH SQUARE IS ONE DAY", size=10, color="#8B949E", mono=True)
    write("activity-mobile.svg", svg(activity, 122, "Contribution activity", "GitHub contribution calendar for the last year.", width=360))


def render_snake(weeks: list[dict], *, light: bool) -> None:
    palette = ["#EBEDF0", "#9BE9A8", "#40C463", "#30A14E", "#216E39"] if light else ["#21262D", "#0E4429", "#006D32", "#26A641", "#39D353"]
    counts = [day["contributionCount"] for week in weeks for day in week["contributionDays"]]
    max_count = max(counts, default=0)
    body = txt(24, 30, "CONTRIBUTION PATH", size=12, color="#0969DA" if light else "#79C0FF", mono=True)
    body += '<style>.snake{stroke-dasharray:48 952;animation:crawl 16s linear infinite}@keyframes crawl{to{stroke-dashoffset:-1000}}@media(prefers-reduced-motion:reduce){.snake{animation:none}}</style>'
    for col, week in enumerate(weeks[-53:]):
        for row, day in enumerate(week["contributionDays"]):
            count = day["contributionCount"]
            level = min(4, max(1, round(count / max_count * 4))) if count else 0
            body += f'<rect x="{27 + col * 10}" y="{42 + row * 10}" width="8" height="8" rx="1.5" fill="{palette[level]}"/>'
    points = []
    for col in range(min(len(weeks), 53)):
        rows = range(7) if col % 2 == 0 else range(6, -1, -1)
        points.extend((31 + col * 10, 46 + row * 10) for row in rows)
    if points:
        path = "M" + " ".join(f"{x},{y}" if index == 0 else f"L{x},{y}" for index, (x, y) in enumerate(points))
        body += f'<path class="snake" d="{path}" pathLength="1000" fill="none" stroke="#0969DA" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
    name = "snake-light.svg" if light else "snake-dark.svg"
    write(name, svg(body, 128, "GitHub contribution snake", "An animated path across actual GitHub contribution days.", light=light))


def font(size: int) -> ImageFont.ImageFont:
    for candidate in (
        "C:/Windows/Fonts/consola.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size=size)


def save_gif(name: str, frames: list[Image.Image], durations: list[int]) -> None:
    indexed = [frame.quantize(colors=32, method=Image.Quantize.MEDIANCUT) for frame in frames]
    indexed[0].save(
        ASSETS / name,
        save_all=True,
        append_images=indexed[1:],
        duration=durations,
        loop=0,
        optimize=True,
        disposal=2,
    )


def render_typing_gif(*, mobile: bool = False) -> None:
    phrases = [
        "Backend Developer",
        "Building Reliable Systems",
        "API & Database Engineering",
        "System Architecture Enthusiast",
        "Exploring Cloud & DevOps",
    ]
    frames: list[Image.Image] = []
    durations: list[int] = []
    face = font(15 if mobile else 18)
    width = 360 if mobile else 600
    prompt_x = 14 if mobile else 20
    line_x = 34 if mobile else 44
    first = Image.new("RGB", (width, 62), "#161B22")
    first_draw = ImageDraw.Draw(first)
    first_draw.rounded_rectangle((0, 0, width - 1, 61), radius=8, outline="#30363D", width=1)
    first_draw.text((prompt_x, 20), ">", font=face, fill="#58A6FF")
    first_draw.text((line_x, 20), phrases[0], font=face, fill="#F0F6FC")
    frames.append(first)
    durations.append(1000)
    for phrase in phrases[1:] + phrases[:1]:
        steps = min(len(phrase), 14)
        for step in range(1, steps + 1):
            shown = phrase[:round(len(phrase) * step / steps)]
            frame = Image.new("RGB", (width, 62), "#161B22")
            draw = ImageDraw.Draw(frame)
            draw.rounded_rectangle((0, 0, width - 1, 61), radius=8, outline="#30363D", width=1)
            draw.text((prompt_x, 20), ">", font=face, fill="#58A6FF")
            draw.text((line_x, 20), shown, font=face, fill="#F0F6FC")
            cursor_x = min(width - 14, line_x + round(draw.textlength(shown, font=face)) + 3)
            draw.rectangle((cursor_x, 21, cursor_x + 1, 40), fill="#58A6FF")
            frames.append(frame)
            durations.append(75 if step < steps else 1000)
    save_gif("typing-mobile.gif" if mobile else "typing.gif", frames, durations)


def render_snake_gif(weeks: list[dict], *, light: bool) -> None:
    days = [week["contributionDays"] for week in weeks[-53:]]
    counts = [day["contributionCount"] for week in days for day in week]
    max_count = max(counts, default=0)
    palette = ["#EBEDF0", "#9BE9A8", "#40C463", "#30A14E", "#216E39"] if light else ["#21262D", "#0E4429", "#006D32", "#26A641", "#39D353"]
    path = [(31 + col * 10, 46 + row * 10) for col in range(len(days))
            for row in (range(7) if col % 2 == 0 else range(6, -1, -1))]
    frames: list[Image.Image] = []
    durations: list[int] = []
    for frame_index in range(48):
        frame = Image.new("RGB", (600, 128), "#FFFFFF" if light else "#161B22")
        draw = ImageDraw.Draw(frame)
        draw.rounded_rectangle((0, 0, 599, 127), radius=9, outline="#D0D7DE" if light else "#30363D", width=1)
        draw.text((24, 13), "CONTRIBUTION PATH", font=font(12), fill="#0969DA" if light else "#79C0FF")
        for col, week in enumerate(days):
            for row, day in enumerate(week):
                count = day["contributionCount"]
                level = min(4, max(1, round(count / max_count * 4))) if count else 0
                x, y = 27 + col * 10, 42 + row * 10
                draw.rounded_rectangle((x, y, x + 7, y + 7), radius=1, fill=palette[level])
        head = round(frame_index * (len(path) - 1) / 47)
        tail = path[max(0, head - 8):head + 1]
        if len(tail) > 1:
            draw.line(tail, fill="#0969DA" if light else "#58A6FF", width=3, joint="curve")
        if tail:
            x, y = tail[-1]
            draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill="#0969DA" if light else "#58A6FF")
        frames.append(frame)
        durations.append(110)
    save_gif("snake-light.gif" if light else "snake-dark.gif", frames, durations)


def main() -> None:
    user = fetch()
    repos = user["repositories"]
    calendar = user["contributionsCollection"]["contributionCalendar"]
    weeks = calendar["weeks"]
    days = [day for week in weeks for day in week["contributionDays"]]
    ASSETS.mkdir(exist_ok=True)
    render_overview(repos, calendar)
    render_streak(days)
    render_languages(repos)
    render_activity(weeks)
    render_mobile(repos, calendar, days, weeks)
    render_snake(weeks, light=True)
    render_snake(weeks, light=False)
    render_typing_gif()
    render_typing_gif(mobile=True)
    render_snake_gif(weeks, light=True)
    render_snake_gif(weeks, light=False)
    print(f"Rendered profile SVGs from {repos['totalCount']} public repositories and {len(days)} calendar days.")


if __name__ == "__main__":
    main()
