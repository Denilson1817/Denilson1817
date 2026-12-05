"""Genera dark_mode.svg y light_mode.svg: tarjeta estilo neofetch para el README.

Lee el arte ASCII (ascii.txt), los datos fijos (profile.json) y las
estadísticas en vivo de la API de GitHub. Solo usa la biblioteca estándar,
así el workflow no necesita instalar nada.

Token: variable GH_TOKEN o GITHUB_TOKEN. En local:
    GH_TOKEN=$(gh auth token) python generate.py
"""
import json
import os
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")

WIDTH = 58          # columnas del bloque de texto
FONT_SIZE = 16
LINE_HEIGHT = 20
CHAR_W = 9.7        # ancho de un carácter a 16px en las fuentes monoespaciadas comunes
ART_X = 15
GAP = 20            # separación entre el retrato y el texto

THEMES = {
    "dark_mode.svg": {
        "bg": "#161b22", "text": "#c9d1d9", "key": "#ffa657", "value": "#a5d6ff",
        "add": "#3fb950", "del": "#f85149", "cc": "#616e7f",
        "panel": "#0d1117", "art": "#c9d1d9",
    },
    "light_mode.svg": {
        "bg": "#f6f8fa", "text": "#24292f", "key": "#953800", "value": "#0a3069",
        "add": "#1a7f37", "del": "#cf222e", "cc": "#8c959f",
        # El retrato va sobre un panel oscuro en los dos temas, como la foto original.
        "panel": "#0d1117", "art": "#c9d1d9",
    },
}


# --------------------------------------------------------------------- API

def request(url, data=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-card"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return resp.status, (json.loads(raw) if raw else None)


def graphql(query, **variables):
    _, result = request("https://api.github.com/graphql", {"query": query, "variables": variables})
    if result.get("errors"):
        raise RuntimeError(result["errors"])
    return result["data"]


REPOS_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    repositories(first: 100, after: $after,
                 ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { nameWithOwner isFork stargazerCount owner { login } }
    }
  }
}"""

COMMITS_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) { totalCommitContributions }
  }
}"""


def fetch_stats(login):
    repos, after = [], None
    while True:
        user = graphql(REPOS_QUERY, login=login, after=after)["user"]
        page = user["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]

    owned = [r for r in repos if r["owner"]["login"].lower() == login.lower()]

    # La API solo deja pedir contribuciones de un año a la vez.
    commits = 0
    start_year = int(user["createdAt"][:4])
    now = datetime.now(timezone.utc)
    for year in range(start_year, now.year + 1):
        data = graphql(COMMITS_QUERY, login=login,
                       **{"from": f"{year}-01-01T00:00:00Z",
                          "to": min(now, datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)).isoformat()})
        commits += data["user"]["contributionsCollection"]["totalCommitContributions"]

    added = deleted = 0
    for repo in repos:
        if repo["isFork"]:
            continue
        a, d = repo_loc(repo["nameWithOwner"], login)
        added, deleted = added + a, deleted + d

    return {
        "repos": len(owned),
        "contributed": user["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in owned),
        "followers": user["followers"]["totalCount"],
        "commits": commits,
        "added": added,
        "deleted": deleted,
    }


def repo_loc(name_with_owner, login):
    """Líneas añadidas/borradas por el usuario en un repo (estadísticas de GitHub)."""
    url = f"https://api.github.com/repos/{name_with_owner}/stats/contributors"
    for _ in range(8):
        try:
            status, data = request(url)
        except urllib.error.HTTPError:
            return 0, 0
        if status == 202:      # GitHub las está calculando: reintentar
            time.sleep(3)
            continue
        for contributor in data or []:
            author = contributor.get("author") or {}
            if author.get("login", "").lower() == login.lower():
                return (sum(w["a"] for w in contributor["weeks"]),
                        sum(w["d"] for w in contributor["weeks"]))
        return 0, 0
    print(f"aviso: sin estadísticas para {name_with_owner}")
    return 0, 0


# ------------------------------------------------------------ composición

def uptime(since):
    """Tiempo transcurrido desde `since` (tu fecha de nacimiento): tu edad, al día."""
    start, today = date.fromisoformat(since), date.today()
    months = (today.year - start.year) * 12 + today.month - start.month
    days = today.day - start.day
    if days < 0:
        months -= 1
        prev = date(today.year, today.month, 1).toordinal() - 1
        days += date.fromordinal(prev).day
    y, m = divmod(months, 12)
    plural = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"
    return f"{plural(y, 'year')}, {plural(m, 'month')}, {plural(days, 'day')}"


def dots(n):
    return " " + "." * max(1, n) + " "


def kv(key, value, width, prefix=True):
    """'. Key: ....... value' ajustado exactamente a `width` columnas."""
    value = str(value)
    head = ". " if prefix else ""
    n = width - len(head) - len(key) - 1 - len(value) - 2
    if n < 1:
        print(f"aviso: '{key}: {value}' no cabe, acórtalo {1 - n} caracteres")
    return [(head, "cc"), (key + ":", "key"), (dots(n), "cc"), (value, "value")]


def header(title):
    return [(title + " ", "text"), ("-" * (WIDTH - len(title) - 1), "cc")]


def build_lines(profile, stats):
    lines = [header(profile["title"])]
    for section in profile["sections"]:
        for key, value in section:
            lines.append(kv(key, value.replace("{uptime}", uptime(profile["birthday"])), WIDTH))
        lines.append([(".", "cc")])

    lines.append(header("- Contact"))
    for key, value in profile["contact"]:
        lines.append(kv(key, value, WIDTH))
    lines.append([(".", "cc")])

    s = stats
    left = 31
    right = WIDTH - left - 3
    lines.append(header("- GitHub Stats"))
    lines.append(kv("Repos", f"{s['repos']} {{Contributed: {s['contributed']}}}", left)
                 + [(" | ", "cc")] + kv("Stars", s["stars"], right, prefix=False))
    lines.append(kv("Commits", f"{s['commits']:,}", left)
                 + [(" | ", "cc")] + kv("Followers", s["followers"], right, prefix=False))
    total = f"{s['added'] - s['deleted']:,}"
    tail = f" ( {s['added']:,}++, {s['deleted']:,}-- )"
    loc = kv("Lines of Code", total, WIDTH - len(tail))
    lines.append(loc + [(" ( ", "text"), (f"{s['added']:,}++", "add"), (", ", "text"),
                        (f"{s['deleted']:,}--", "del"), (" )", "text")])
    return lines


FONT_FAMILY = "Consolas, 'DejaVu Sans Mono', Menlo, 'Liberation Mono', 'Noto Sans Mono', monospace"


def color_runs(row, colors):
    """Agrupa caracteres seguidos del mismo color en un solo <tspan>."""
    runs = []
    for ch, color in zip(row, colors):
        if runs and (ch == " " or runs[-1][1] == color):
            runs[-1][0] += ch          # los espacios no se ven: se suman al tramo actual
        else:
            runs.append([ch, color])
    return "".join(f'<tspan fill="{color}">{escape(txt)}</tspan>' for txt, color in runs)


def render(art, colors, lines, theme):
    text_height = len(lines) * LINE_HEIGHT
    # El retrato se escala para ocupar exactamente la misma altura que el texto.
    art_line = text_height / len(art)
    art_font = art_line / 1.25
    art_char = CHAR_W * art_font / FONT_SIZE
    text_x = round(ART_X + max(map(len, art)) * art_char + GAP)
    svg_width = round(text_x + WIDTH * CHAR_W + ART_X)
    height = text_height + 30
    top = 15                                   # borde superior de la primera fila
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" font-family="{FONT_FAMILY}" '
        f'width="{svg_width}px" height="{height}px" font-size="{FONT_SIZE}px">',
        "<style>",
        *(f".{name} {{fill: {color};}}" for name, color in theme.items() if name not in ("bg", "panel")),
        "text, tspan {white-space: pre;}",
        "</style>",
        f'<rect width="{svg_width}px" height="{height}px" fill="{theme["bg"]}" rx="15"/>',
        f'<rect x="{ART_X - 7}" y="8" width="{max(map(len, art)) * art_char + 14:.0f}px" '
        f'height="{height - 16}px" fill="{theme["panel"]}" rx="10"/>',
        f'<text x="{ART_X}" y="{top}" class="art" font-size="{art_font:.2f}px">',
    ]
    for i, row in enumerate(art):
        body = color_runs(row, colors[i]) if colors else escape(row.rstrip())
        out.append(f'<tspan x="{ART_X}" y="{top + (i + 0.75) * art_line:.2f}">{body}</tspan>')
    out.append("</text>")
    out.append(f'<text x="{text_x}" y="30" class="text">')
    for i, segments in enumerate(lines):
        body = "".join(f'<tspan class="{cls}">{escape(txt)}</tspan>' for txt, cls in segments)
        out.append(f'<tspan x="{text_x}" y="{top + (i + 0.75) * LINE_HEIGHT:.0f}">{body}</tspan>')
    out.append("</text>")
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--cached", action="store_true",
                        help="reutiliza las estadísticas de la última ejecución (solo para pruebas locales)")
    args = parser.parse_args()

    with open(os.path.join(HERE, "profile.json"), encoding="utf-8") as f:
        profile = json.load(f)
    with open(os.path.join(HERE, "ascii.json"), encoding="utf-8") as f:
        art = json.load(f)

    cache = os.path.join(HERE, ".stats-cache.json")
    if args.cached and os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            stats = json.load(f)
    else:
        stats = fetch_stats(profile["user"])
        with open(cache, "w", encoding="utf-8") as f:
            json.dump(stats, f)
    print(json.dumps(stats, indent=2))

    lines = build_lines(profile, stats)
    for filename, theme in THEMES.items():
        with open(os.path.join(HERE, filename), "w", encoding="utf-8") as f:
            f.write(render(art["lines"], art.get("colors"), lines, theme))
        print(f"escrito {filename}")


if __name__ == "__main__":
    main()
