"""Compila Unir PDF a código nativo C con Nuitka."""

from pathlib import Path
import shutil
import subprocess
import sys
import zipfile


def _create_portable_zip(bundle_dir: Path, zip_path: Path) -> None:
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for item in sorted(bundle_dir.rglob("*")):
            if item.is_file():
                arcname = Path(bundle_dir.name) / item.relative_to(bundle_dir)
                zf.write(item, arcname)


def _copy_pymupdf_mupdf(venv_site: Path, final_dist: Path) -> None:
    """Copia _extra.pyd en pymupdf/ y mupdf.py + binarios junto al .exe (fallback 'import mupdf')."""
    src_pkg = venv_site / "pymupdf"
    dst_pkg = final_dist / "pymupdf"
    dst_pkg.mkdir(parents=True, exist_ok=True)
    # pymupdf/extra.py importa _extra de forma relativa dentro del paquete pymupdf/
    extra_src = src_pkg / "_extra.pyd"
    if extra_src.is_file():
        shutil.copy2(extra_src, dst_pkg / "_extra.pyd")
    # pymupdf/__init__.py hace: try: from . import mupdf except: import mupdf
    for name in ("mupdf.py", "_mupdf.pyd", "mupdfcpp64.dll"):
        src = src_pkg / name
        dst = final_dist / name
        if src.is_file():
            shutil.copy2(src, dst)


def main() -> None:
    scripts_dir = Path(__file__).resolve().parent
    root = scripts_dir.parent
    src_dir = root / "src"
    icon_path = src_dir / "assets" / "app_icon.ico"
    icon_png = src_dir / "assets" / "app_icon.png"
    version = "1.0.0"
    out_root = root / "build_nuitka"
    releases_dir = root / "releases"
    out_root.mkdir(parents=True, exist_ok=True)
    releases_dir.mkdir(parents=True, exist_ok=True)

    venv_site = root / ".venv" / "Lib" / "site-packages"

    data_flags = [f"--include-data-files={icon_path}=assets/app_icon.ico"]
    if icon_png.is_file():
        data_flags.append(f"--include-data-files={icon_png}=assets/app_icon.png")

    cmd = [
        sys.executable,
        "-m",
        "nuitka",
        "--standalone",
        "--assume-yes-for-downloads",
        "--windows-console-mode=disable",
        "--enable-plugin=tk-inter",
        "--include-package=customtkinter",
        "--include-package=tkinterdnd2",
        # Evita expandir pymupdf/mupdf.py (2.6 MB SWIG) a 134 MB de C que agota RAM en gcc.
        # Se copia tal cual junto a sus binarios en UnirPDF\ tras compilar.
        "--nofollow-import-to=pymupdf.mupdf",
        "--low-memory",
        "--lto=no",
        *data_flags,
        f"--windows-icon-from-ico={icon_path}",
        "--company-name=Uso Personal",
        "--product-name=Unir PDF",
        "--file-description=Unir PDF - Unir y reordenar archivos PDF",
        f"--file-version={version}.0",
        f"--product-version={version}.0",
        "--copyright=Uso personal",
        "--output-filename=UnirPDF.exe",
        f"--output-dir={out_root}",
        str(src_dir / "app.py"),
    ]

    print("Ejecutando Nuitka:")
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)

    # Nuitka genera app.dist/ -> renombrar a UnirPDF/ para una carpeta limpia
    raw_dist = out_root / "app.dist"
    final_dist = out_root / "UnirPDF"
    if raw_dist.is_dir():
        if final_dist.exists():
            shutil.rmtree(final_dist)
        raw_dist.rename(final_dist)

    if not (final_dist / "UnirPDF.exe").is_file():
        raise FileNotFoundError(f"No se encontró {final_dist / 'UnirPDF.exe'}")

    _copy_pymupdf_mupdf(venv_site, final_dist)

    zip_path = releases_dir / f"UnirPDF-{version}-windows-amd64.zip"
    print(f"Creando paquete portable: {zip_path} ...")
    _create_portable_zip(final_dist, zip_path)
    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"Listo: {final_dist / 'UnirPDF.exe'}")
    print(f"Zip portable: {zip_path} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
