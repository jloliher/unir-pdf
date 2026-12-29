#!/usr/bin/env bash
set -euo pipefail

# Construye un paquete .deb autocontenido para Debian / Ubuntu / Linux Mint.
# Uso (en un sistema Linux):
#   bash scripts/build_deb.sh
# Salida:
#   releases/unir-pdf_1.0.0_amd64.deb
# Instalación:
#   sudo dpkg -i releases/unir-pdf_1.0.0_amd64.deb

APP_NAME="unir-pdf"
VERSION="1.0.0"
ARCH="$(dpkg --print-architecture)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv-linux"
BUILD_ROOT="$ROOT_DIR/build_linux"
OUT_DIR="$ROOT_DIR/releases"
PKG_DIR="$BUILD_ROOT/${APP_NAME}_${VERSION}_${ARCH}"

echo "==> Preparando entorno virtual de Linux en $VENV_DIR"
python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/python" -m pip install --upgrade pip
"$VENV_DIR/bin/python" -m pip install -r "$ROOT_DIR/requirements.txt" pyinstaller

echo "==> Generando icono PNG"
"$VENV_DIR/bin/python" "$ROOT_DIR/scripts/make_icon.py"

echo "==> Compilando binario autocontenido (PyInstaller --onedir)"
rm -rf "$BUILD_ROOT"
mkdir -p "$BUILD_ROOT" "$OUT_DIR"

"$VENV_DIR/bin/pyinstaller" \
  --noconfirm --clean --onedir --windowed \
  --name UnirPDF \
  --distpath "$BUILD_ROOT/dist" \
  --workpath "$BUILD_ROOT/work" \
  --specpath "$BUILD_ROOT/work" \
  --add-data "$ROOT_DIR/src/assets/app_icon.png:assets" \
  --collect-all customtkinter \
  --collect-all tkinterdnd2 \
  --exclude-module pypdf \
  "$ROOT_DIR/src/app.py"

echo "==> Montando estructura del paquete .deb"
mkdir -p \
  "$PKG_DIR/DEBIAN" \
  "$PKG_DIR/opt/$APP_NAME" \
  "$PKG_DIR/usr/bin" \
  "$PKG_DIR/usr/share/applications" \
  "$PKG_DIR/usr/share/icons/hicolor/256x256/apps" \
  "$PKG_DIR/usr/share/doc/$APP_NAME"

cp -a "$BUILD_ROOT/dist/UnirPDF/." "$PKG_DIR/opt/$APP_NAME/"
install -m 644 "$ROOT_DIR/src/assets/app_icon.png" \
  "$PKG_DIR/usr/share/icons/hicolor/256x256/apps/$APP_NAME.png"
install -m 644 "$ROOT_DIR/LICENSE" "$PKG_DIR/usr/share/doc/$APP_NAME/copyright"

cat > "$PKG_DIR/usr/bin/$APP_NAME" <<EOF
#!/usr/bin/env bash
exec /opt/$APP_NAME/UnirPDF "\$@"
EOF
chmod 755 "$PKG_DIR/usr/bin/$APP_NAME"

cat > "$PKG_DIR/usr/share/applications/$APP_NAME.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Unir PDF
Comment=Une, reordena, rota y previsualiza archivos PDF
Exec=$APP_NAME
Icon=$APP_NAME
Terminal=false
Categories=Office;Utility;
MimeType=application/pdf;
StartupWMClass=Unir PDF
EOF
chmod 644 "$PKG_DIR/usr/share/applications/$APP_NAME.desktop"

INSTALLED_KB="$(du -sk "$PKG_DIR/opt/$APP_NAME" | cut -f1)"

cat > "$PKG_DIR/DEBIAN/control" <<EOF
Package: $APP_NAME
Version: $VERSION
Section: utils
Priority: optional
Architecture: $ARCH
Installed-Size: $INSTALLED_KB
Maintainer: Uso Personal <noreply@example.com>
Depends: xdg-utils, libx11-6, libxcursor1, libxrender1, libxext6, libfontconfig1
Description: Une, reordena, rota y previsualiza archivos PDF
 Aplicacion con interfaz visual para unir 2 o mas archivos PDF, elegir
 el orden por documento o por pagina suelta, definir rangos, rotar
 paginas y abrir documentos protegidos con contrasena.
 Licencia: AGPL-3.0.
EOF
chmod 644 "$PKG_DIR/DEBIAN/control"
chmod 755 "$PKG_DIR/DEBIAN"

cat > "$PKG_DIR/DEBIAN/postinst" <<'EOF'
#!/usr/bin/env bash
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
EOF
chmod 755 "$PKG_DIR/DEBIAN/postinst"

DEB_FILE="$OUT_DIR/${APP_NAME}_${VERSION}_${ARCH}.deb"
rm -f "$DEB_FILE"
dpkg-deb --build --root-owner-group "$PKG_DIR" "$DEB_FILE"

rm -rf "$BUILD_ROOT"
echo ""
echo "Listo: $DEB_FILE"
echo "Instálalo con: sudo dpkg -i \"$DEB_FILE\""
