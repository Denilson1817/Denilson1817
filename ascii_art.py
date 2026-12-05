"""Convierte una foto en arte ASCII para la tarjeta del perfil.

Uso:
    python ascii_art.py foto.png                     # escribe ascii.txt
    python ascii_art.py foto_git_recortada.png -w 40 -e 0.9 -b 2 -l 5   # la del perfil

Requiere Pillow (pip install pillow). Solo se ejecuta en local: el
resultado (ascii.txt) se sube al repo y el workflow lo reutiliza.

Consejos:
- Funciona mucho mejor con el fondo quitado (PNG transparente): el fondo
  queda en blanco y solo se dibuja la persona.
- Por defecto las zonas oscuras usan caracteres densos (pelo, ropa); usa
  --normal para lo contrario.
- Si sale "ruido", sube --blur o baja --levels; si sale plano, al revés.
"""
import argparse

from PIL import Image, ImageFilter, ImageOps

# Del carácter más denso al más vacío.
RAMP = "@%#*+=-:. "


def convert(path, width=44, normal=False, contrast=2, equalize=0.7, blur=1.0, levels=9):
    src = Image.open(path).convert("RGBA")
    alpha = src.getchannel("A")
    opaque = alpha.point(lambda a: 255 if a >= 128 else 0)
    gray = src.convert("L")
    img = ImageOps.autocontrast(gray, cutoff=contrast, mask=opaque)
    if equalize:
        # Mezcla con la imagen ecualizada: saca textura en zonas oscuras (pelo, ropa).
        img = Image.blend(img, ImageOps.equalize(gray, mask=opaque), equalize)
    # El desenfoque quita el ruido de la foto antes de reducirla.
    img = img.filter(ImageFilter.GaussianBlur(blur))
    # Los caracteres son ~2 veces más altos que anchos: se compensa la altura.
    height = max(1, round(img.height / img.width * width * 0.5))
    img = img.resize((width, height), Image.LANCZOS)
    alpha = alpha.resize((width, height), Image.LANCZOS)

    ramp = RAMP[::-1] if normal else RAMP
    lines = []
    for y in range(height):
        row = []
        for x in range(width):
            if alpha.getpixel((x, y)) < 128:
                row.append(" ")
                continue
            # Posterizar a `levels` tonos da zonas limpias en vez de ruido.
            level = min(levels - 1, img.getpixel((x, y)) * levels // 256)
            row.append(ramp[round(level / max(1, levels - 1) * (len(ramp) - 1))])
        lines.append("".join(row).rstrip())
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("image")
    p.add_argument("-w", "--width", type=int, default=44, help="columnas (default 44)")
    p.add_argument("-n", "--normal", action="store_true",
                   help="zonas claras con caracteres densos (default: las oscuras)")
    p.add_argument("-c", "--contrast", type=float, default=2, help="%% de recorte del autocontraste")
    p.add_argument("-e", "--equalize", type=float, default=0.7,
                   help="0-1: cuánto mezclar con la imagen ecualizada (default 0.7)")
    p.add_argument("-b", "--blur", type=float, default=1.0, help="desenfoque antes de reducir (default 1)")
    p.add_argument("-l", "--levels", type=int, default=9, help="número de tonos (default 9)")
    p.add_argument("-o", "--output", default="ascii.txt")
    a = p.parse_args()
    art = convert(a.image, a.width, a.normal, a.contrast, a.equalize, a.blur, a.levels)
    with open(a.output, "w", encoding="utf-8") as f:
        f.write(art + "\n")
    print(art)
