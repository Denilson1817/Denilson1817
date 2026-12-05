"""Convierte una foto en arte ASCII fiel para la tarjeta del perfil.

Uso (el retrato actual del perfil):
    python ascii_art.py Denilson-git.jpg --cols 57 --crop 0,110,250,400 --black 20 --white 200 \
        --gamma 0.45 --local 1.5 --color

Escribe ascii.json, que generate.py usa para dibujar la tarjeta. Requiere
Pillow (pip install pillow) y solo se ejecuta en local: ascii.json se sube
al repo y el workflow lo reutiliza.

Cómo funciona:
- El retrato se dibuja sobre un panel oscuro (como la foto), así que lo claro
  de la foto lleva más "tinta": caracteres claros sobre fondo oscuro.
- La densidad de cada carácter se mide con una fuente monoespaciada real, y
  cada celda recibe el carácter cuya densidad se parece más a ese pedazo de
  foto (con --charset shape también se compara la forma).
- --black/--white/--gamma ajustan los tonos y --local resalta detalles en
  zonas oscuras (lentes, cara). Con --color cada carácter toma el color de
  la foto.
"""
import argparse
import colorsys
import json
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))

# Fuentes con las mismas proporciones que las de la tarjeta (0.6 em de ancho).
FONTS = [
    "/usr/share/fonts/google-noto-vf/NotoSansMono[wght].ttf",
    "/usr/share/fonts/dejavu-sans-mono-fonts/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/liberation-mono-fonts/LiberationMono-Regular.ttf",
    "DejaVuSansMono.ttf",
]
CHARSETS = {
    # La rampa clásica de 70 caracteres del ASCII art.
    "ramp": "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. ",
    # Símbolos y letras que funcionan como líneas: para comparar formas.
    "shape": " .,:;'`\"-_~^=+*<>!|/\\()[]{}?1iIlLtjJ7TYVvxXoO0cC#%@&8$MW",
}
CELL_RATIO = 0.6 * 16 / 20      # ancho/alto de una celda de texto (letra de 16px, línea de 20px)
GRID = (3, 6)                   # subceldas por carácter al medir tinta


def load_font(size):
    for path in FONTS:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    raise SystemExit("No encontré una fuente monoespaciada; agrega su ruta a FONTS.")


def glyph_features(chars):
    """Cuánta tinta tiene cada carácter en cada una de sus subceldas (0-1)."""
    font = load_font(80)
    width = round(font.getlength("M"))
    height = round(width / CELL_RATIO)
    glyphs = []
    for ch in dict.fromkeys(chars):
        img = Image.new("L", (width, height), 0)
        # La línea base cae al 75 % de la celda, igual que en la tarjeta.
        ImageDraw.Draw(img).text((0, height * 0.75), ch, fill=255, font=font, anchor="ls")
        feats = [v / 255 for v in img.resize(GRID, Image.BOX).tobytes()]
        glyphs.append((ch, feats, sum(feats) / len(feats)))
    return glyphs


def to_ascii(gray, cols, rows, glyphs, shape):
    """Elige, celda por celda, el carácter que mejor reproduce ese pedazo de foto."""
    gx, gy = GRID
    n = gx * gy
    small = gray.resize((cols * gx, rows * gy), Image.BOX).load()
    # Tinta máxima por subcelda: el perfil medio de los caracteres más densos.
    # Ningún carácter llena los márgenes de su celda, así que una zona blanca
    # se compara contra ese perfil y no contra una celda llena (que no existe).
    densest = sorted(glyphs, key=lambda g: g[2], reverse=True)[:6]
    profile = [sum(g[1][k] for g in densest) / len(densest) for k in range(n)]
    lines = []
    for r in range(rows):
        row = []
        for c in range(cols):
            target = [small[c * gx + k % gx, r * gy + k // gx] / 255 * profile[k] for k in range(n)]
            tmean = sum(target) / n

            def error(glyph):
                _, feats, mean = glyph
                tone = n * (tmean - mean) ** 2
                if not shape:
                    return tone
                return tone + shape * sum((a - b) ** 2 for a, b in zip(target, feats))

            row.append(min(glyphs, key=error)[0])
        lines.append("".join(row))
    return lines


def tint(rgb):
    """Color de la foto, aclarado para que se lea sobre el panel oscuro."""
    h, l, s = colorsys.rgb_to_hls(*(v / 255 for v in rgb))
    l, s = 0.55 + 0.35 * l, min(1.0, s * 1.25)
    return "#%02x%02x%02x" % tuple(round(v * 255) for v in colorsys.hls_to_rgb(h, l, s))


def convert(path, cols=67, crop=None, black=None, white=None, gamma=1.0, local=0.0,
            charset="ramp", color=False):
    img = Image.open(path).convert("RGB")
    if crop:
        img = img.crop(crop)
    rows = round(img.height / img.width * cols * CELL_RATIO)

    gray = img.convert("L")
    if black is None and white is None:
        gray = ImageOps.autocontrast(gray, cutoff=1)
    else:
        # Niveles: por debajo de `black` no hay tinta; por encima de `white`, la máxima.
        lo, hi = black or 0, white or 255
        gray = gray.point(lambda v: round(255 * min(1, max(0, (v - lo) / (hi - lo)))))
    if gamma != 1:
        gray = gray.point(lambda v: round(255 * (v / 255) ** gamma))
    if local:
        # Contraste local: compara cada punto con su entorno y amplifica la diferencia.
        radius = max(img.size) / 25
        gray = gray.filter(ImageFilter.UnsharpMask(radius=radius, percent=round(local * 100), threshold=0))

    glyphs = glyph_features(CHARSETS[charset])
    art = {"lines": to_ascii(gray, cols, rows, glyphs, shape=1.0 if charset == "shape" else 0.0)}
    if color:
        cells = img.resize((cols, rows), Image.BOX).load()
        art["colors"] = [[tint(cells[c, r]) for c in range(cols)] for r in range(rows)]
    return art


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Foto → arte ASCII (ascii.json) para la tarjeta.")
    p.add_argument("image")
    p.add_argument("--cols", type=int, default=67, help="columnas (default 67; las filas salen solas)")
    p.add_argument("--crop", help="recorte opcional: x1,y1,x2,y2 en píxeles de la foto")
    p.add_argument("--black", type=int, help="nivel 0-255 que queda vacío (por debajo, nada de tinta)")
    p.add_argument("--white", type=int, help="nivel 0-255 que lleva la tinta máxima")
    p.add_argument("--gamma", type=float, default=1.0, help="<1 aclara los medios tonos, >1 los oscurece")
    p.add_argument("--local", type=float, default=0.0, help="contraste local (0 = nada, 1.5 = fuerte)")
    p.add_argument("--charset", choices=sorted(CHARSETS), default="ramp",
                   help="ramp: por densidad, estilo clásico (default); shape: compara también la forma")
    p.add_argument("--color", action="store_true", help="cada carácter toma el color de la foto")
    p.add_argument("-o", "--output", default=os.path.join(HERE, "ascii.json"))
    a = p.parse_args()
    crop = tuple(int(v) for v in a.crop.split(",")) if a.crop else None
    art = convert(a.image, a.cols, crop, a.black, a.white, a.gamma, a.local, a.charset, a.color)
    with open(a.output, "w", encoding="utf-8") as f:
        json.dump(art, f, ensure_ascii=False)
    print("\n".join(art["lines"]))
