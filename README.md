# Unir PDF

Aplicación de escritorio para Windows y Linux que permite unir 2 o más archivos PDF, reordenar documentos o páginas sueltas, seleccionar rangos, rotar páginas, previsualizar el contenido y trabajar con documentos protegidos por contraseña.

Licenciado bajo **GNU Affero General Public License v3.0 (`AGPL-3.0`)** — ver [`LICENSE`](LICENSE) y [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md).

---

## Capturas de pantalla

**Modo Por archivos** — orden, rangos de páginas y rotación por documento:

![Modo Por archivos](docs/screenshots/modo-archivos.png)

**Modo Por páginas** — cuadrícula visual con páginas intercaladas y colores por archivo de origen:

![Modo Por páginas intercaladas](docs/screenshots/modo-paginas-intercaladas.png)

**Vista previa ampliada** — inspección de páginas antes de unir:

![Vista previa ampliada](docs/screenshots/vista-previa.png)

---

## Funciones

- **Añadir 2 o más PDFs** mediante el botón **＋ Añadir PDFs** o **arrastrando y soltando** los archivos sobre la ventana.
- **Modo Por archivos:**
  - Cambia el orden con **▲ / ▼**, ordena alfabéticamente (**A-Z Ordenar**) o invierte la lista (**↕ Invertir**).
  - Elige qué páginas incluir usando rangos (ej. `1-3, 5`, `4-`, `-2`, `3-1`).
  - Rota cualquier PDF (`0°`, `90°`, `180°`, `270°`), duplícalo (**⧉**) o quítalo (**✕**).
- **Modo Por páginas:**
  - Cuadrícula visual con miniaturas reales identificadas por color según el archivo de origen.
  - Mueve páginas sueltas entre distintos PDFs (**◄ / ►**), rótalas (**↻**) o exclúyelas (**✕**).
  - Botón **⇄ Intercalar** para alternar páginas entre PDFs (`A1, B1, A2, B2...`).
- **Vista previa ampliada:** pulsa en cualquier miniatura o en **👁 Ver** (navegable con las flechas del teclado y ajustada automáticamente al tamaño de pantalla).
- **PDFs protegidos con contraseña:** solicita la contraseña al cargarlos (incluye cifrado AES-256).
- **Guardado seguro** mediante archivo temporal en la carpeta de destino y tema **Oscuro / Claro**.

---

## Descarga e instalación

Los binarios compilados están disponibles en la sección [**Releases (v1.0.0)**](https://github.com/jloliher/unir-pdf/releases/tag/v1.0.0) del repositorio ([`SHA256SUMS.txt`](https://github.com/jloliher/unir-pdf/releases/download/v1.0.0/SHA256SUMS.txt)).

### Windows (`UnirPDF-1.0.0-windows-amd64.zip`)
1. Descarga [**`UnirPDF-1.0.0-windows-amd64.zip`**](https://github.com/jloliher/unir-pdf/releases/download/v1.0.0/UnirPDF-1.0.0-windows-amd64.zip) y descomprímelo en cualquier carpeta o USB.
2. Ejecuta **`UnirPDF\UnirPDF.exe`**.

> **Aviso de Windows SmartScreen:** Al ser un ejecutable independiente sin firma digital comercial, la primera vez podría aparecer *"Windows protegió su PC"*. Pulsa **Más información → Ejecutar de todas formas**.

### Linux (`unir-pdf_1.0.0_amd64.deb`)
Compatible con Debian, Ubuntu, Linux Mint y derivados. Descarga [**`unir-pdf_1.0.0_amd64.deb`**](https://github.com/jloliher/unir-pdf/releases/download/v1.0.0/unir-pdf_1.0.0_amd64.deb) e instálalo con:

```bash
sudo dpkg -i unir-pdf_1.0.0_amd64.deb
```

Si en algún equipo mínimo faltara alguna dependencia del sistema:

```bash
sudo apt -f install
```

Después aparecerá **Unir PDF** en el menú de aplicaciones (categoría *Oficina*) y también podrá abrirse desde la terminal con `unir-pdf`.

---

## Compilar desde el código fuente

Los ejecutables se generan con los scripts de la carpeta `scripts/`.

### Windows: preparar el entorno de compilación

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r scripts\requirements-build.txt
```

- **Nuitka `--standalone`:** ejecuta `scripts\build_nuitka.bat` (o `.\.venv\Scripts\python.exe scripts\build_nuitka.py`).
  - La primera vez descarga **MinGW-w64 (GCC)** automáticamente; las compilaciones posteriores reutilizan `ccache`.
  - Se excluye `pymupdf.mupdf` de la traducción a C (`--nofollow-import-to=pymupdf.mupdf`) para evitar un consumo excesivo de RAM en `gcc`, copiando `_extra.pyd` en `UnirPDF\pymupdf\` y `mupdf.py`, `_mupdf.pyd` y `mupdfcpp64.dll` junto a `UnirPDF.exe`.

### Linux: generar el paquete `.deb`

```bash
sudo apt install python3 python3-venv python3-tk libpython3-dev binutils dpkg
bash scripts/build_deb.sh
```

El script prepara un entorno aislado (`.venv-linux`), genera el icono PNG, compila el binario en `/opt/unir-pdf/` y deja **`releases/unir-pdf_1.0.0_amd64.deb`** listo para instalar con `sudo dpkg -i`.

---

## Estructura del proyecto

```text
unir-pdf/
├── README.md
├── LICENSE                    # Texto completo de AGPL-3.0
├── THIRD_PARTY_LICENSES.md    # Licencias de librerías y herramientas
├── requirements.txt           # Dependencias de la aplicación
├── .gitignore
├── .gitattributes
├── docs/
│   └── screenshots/           # Capturas de pantalla del README
├── src/
│   ├── app.py                 # Interfaz visual (customtkinter + tkinterdnd2)
│   ├── pdf_engine.py          # Motor PDF (PyMuPDF + Pillow)
│   └── assets/
│       ├── app_icon.ico       # Icono para Windows
│       └── app_icon.png       # Icono para Linux
└── scripts/
    ├── build_nuitka.py / .bat # Compilación nativa Windows con Nuitka
    ├── build_deb.sh           # Empaquetado Linux (.deb)
    ├── make_icon.py           # Generador de iconos (.ico y .png)
    └── requirements-build.txt # Dependencias de compilación (Windows / Nuitka)
```

*(La carpeta local `releases/` almacena los binarios finales junto con `SHA256SUMS.txt` y está excluida del repositorio mediante `.gitignore`.)*

---

## Licencia y forks

Este proyecto se publica bajo **AGPL-3.0**. Puedes usar, copiar, modificar, hacer *forks* y redistribuir el código o los binarios libremente, siempre que mantengas los avisos de licencia y publiques el código fuente de cualquier versión modificada bajo **AGPL-3.0**.

> Si quisieras crear una versión de código cerrado/comercial sin cumplir la AGPL-3.0, tendrías que adquirir una licencia comercial de **PyMuPDF** (Artifex) o sustituir `PyMuPDF` en `src/pdf_engine.py` por librerías permisivas (por ejemplo, `pypdf` + `cryptography` + `pypdfium2`).
