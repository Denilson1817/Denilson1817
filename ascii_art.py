"""Convierte una foto en arte ASCII para la tarjeta del perfil.

Uso:
    python ascii_art.py foto.jpg            # escribe ascii.txt
    python ascii_art.py foto.jpg -w 40 -i   # 40 columnas, invertido
    python ascii_art.py foto_recortada.png -w 40 -i -e 0.5   # la del perfil

Requiere Pillow (pip install pillow). Solo se ejecuta en local: el
resultado (ascii.txt) se sube al repo y el workflow lo reutiliza.
"""
import argparse

from PIL import Image, ImageOps

# De más "tinta" a menos. Sobre fondo oscuro, los caracteres densos se ven claros.
RAMP = "@@%%##MWNHg&$k*|!;:,.  "


def convert(path, width, invert, contrast, equalize=0.0):
    """Si la imagen tiene fondo transparente (PNG), ese fondo queda en blanco."""
    src = Image.open(path).convert("RGBA")
    alpha = src.getchannel("A")
    opaque = alpha.point(lambda a: 255 if a >= 128 else 0)
    gray = src.convert("L")
    img = ImageOps.autocontrast(gray, cutoff=contrast, mask=opaque)
    if equalize:
        # Mezcla con la imagen ecualizada: saca textura en zonas muy oscuras (pelo, ropa).
        img = Image.blend(img, ImageOps.equalize(gray, mask=opaque), equalize)
    # Los caracteres son ~2 veces más altos que anchos: se compensa la altura.
    height = max(1, round(img.height / img.width * width * 0.5))
    img = img.resize((width, height), Image.LANCZOS)
    alpha = alpha.resize((width, height), Image.LANCZOS)
    ramp = RAMP if invert else RAMP[::-1]
    step = 256 / len(ramp)
    lines = []
    for y in range(height):
        row = "".join(
            " " if alpha.getpixel((x, y)) < 128
            else ramp[min(len(ramp) - 1, int(img.getpixel((x, y)) / step))]
            for x in range(width))
        lines.append(row.rstrip())
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("image")
    p.add_argument("-w", "--width", type=int, default=40, help="columnas (default 40)")
    p.add_argument("-i", "--invert", action="store_true", help="invierte claro/oscuro")
    p.add_argument("-c", "--contrast", type=float, default=2, help="%% de recorte del autocontraste")
    p.add_argument("-e", "--equalize", type=float, default=0,
                   help="0-1: cuánto mezclar con la imagen ecualizada (default 0)")
    p.add_argument("-o", "--output", default="ascii.txt")
    args = p.parse_args()
    art = convert(args.image, args.width, args.invert, args.contrast, args.equalize)
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(art + "\n")
    print(art)
