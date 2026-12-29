# Licencias de terceros

Este proyecto (**Unir PDF**) se distribuye bajo la licencia **GNU Affero General Public License v3.0 (`AGPL-3.0`)** — consulta el archivo [`LICENSE`](LICENSE).

A continuación se listan las librerías y herramientas utilizadas por la aplicación:

## Dependencias en tiempo de ejecución (incluidas en el ejecutable)

| Paquete | Licencia | Uso | Enlace oficial |
| :--- | :--- | :--- | :--- |
| **PyMuPDF** (`pymupdf`) | Dual: **AGPL-3.0** o licencia comercial de Artifex | Lectura, renderizado de miniaturas, descifrado y unión de PDFs | https://github.com/pymupdf/PyMuPDF |
| **Pillow** (`pillow`) | MIT-CMU | Conversión de imágenes para miniaturas y generación del icono | https://github.com/python-pillow/Pillow |
| **CustomTkinter** (`customtkinter`) | MIT (declarado CC0-1.0 en metadatos) | Componentes modernos de la interfaz gráfica | https://github.com/TomSchimansky/CustomTkinter |
| **tkinterdnd2** (`tkinterdnd2`) | MIT | Soporte de arrastrar y soltar archivos (envuelve `tkdnd`) | https://github.com/Eliav2/tkinterdnd2 |
| **Python** (`CPython` / `tkinter` / `Tcl/Tk`) | PSF License / Tcl/Tk License | Intérprete y biblioteca estándar GUI | https://www.python.org/ |

> Nota sobre **PyMuPDF**: dado que se utiliza bajo su opción **AGPL-3.0**, cualquier redistribución del binario debe ir acompañada del código fuente correspondiente bajo una licencia compatible con AGPL-3.0. Si alguien desea utilizar o distribuir una versión de código cerrado/comercial, necesitaría adquirir una licencia comercial de Artifex o sustituir `PyMuPDF` por librerías permisivas (por ejemplo, `pypdf` + `cryptography` + `pypdfium2`).

## Herramientas de compilación (no imponen AGPL al binario por sí mismas)

| Herramienta | Licencia | Nota |
| :--- | :--- | :--- |
| **Nuitka** (`nuitka`) | AGPL-3.0 con excepción de runtime | La excepción de runtime permite licenciar libremente el ejecutable generado |
| **PyInstaller** (`pyinstaller`) | GPLv2+ con excepción de bootloader | Usado únicamente para empaquetar el `.deb` de Linux (`scripts/build_deb.sh`); la excepción permite distribuir el binario bajo otras licencias |
| **MinGW-w64 / GCC** (descargado por Nuitka) | GPLv3+ con Runtime Library Exception | La excepción de runtime no aplica copyleft al binario compilado |
| **ordered-set** / **zstandard** | MIT / BSD-3-Clause | Dependencias auxiliares de Nuitka |
