"""Genera un icono limpio (.ico) para la aplicación Unir PDF."""

from pathlib import Path
from PIL import Image, ImageDraw


def build_icon(output_path: str | Path | None = None) -> None:
    if output_path is None:
        output_path = Path(__file__).resolve().parent.parent / "src" / "assets" / "app_icon.ico"
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Fondo redondeado azul moderno
    draw.rounded_rectangle((12, 12, 244, 244), radius=48, fill="#2563EB")

    # Documento trasero (esquina superior izquierda)
    draw.rounded_rectangle(
        (52, 46, 152, 174), radius=14, fill="#DBEAFE", outline="#1D4ED8", width=4
    )
    for y in (80, 102, 124):
        draw.rounded_rectangle((72, y, 132, y + 10), radius=4, fill="#93C5FD")

    # Documento delantero (esquina inferior derecha)
    draw.rounded_rectangle(
        (104, 82, 204, 210), radius=14, fill="#FFFFFF", outline="#1E40AF", width=4
    )
    for y in (116, 138, 160):
        draw.rounded_rectangle((124, y, 184, y + 10), radius=4, fill="#BFDBFE")

    # Insignia circular verde con "+" (símbolo de unir)
    cx, cy, r = 186, 186, 40
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#10B981", outline="#FFFFFF", width=5)
    bar_w, bar_len = 10, 20
    draw.rounded_rectangle(
        (cx - bar_len, cy - bar_w // 2, cx + bar_len, cy + bar_w // 2),
        radius=4,
        fill="#FFFFFF",
    )
    draw.rounded_rectangle(
        (cx - bar_w // 2, cy - bar_len, cx + bar_w // 2, cy + bar_len),
        radius=4,
        fill="#FFFFFF",
    )

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(
        out,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    png_out = out.with_suffix(".png")
    img.save(png_out, format="PNG")
    print(f"Iconos generados: {out.resolve()} y {png_out.resolve()}")


if __name__ == "__main__":
    build_icon()
