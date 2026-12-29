"""Lógica de lectura, vista previa y unión de archivos PDF."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
import os
import tempfile
import uuid

import pymupdf
from PIL import Image


# Paleta de colores suaves/distinguibles para identificar cada PDF de origen
DOC_COLORS = [
    "#3B82F6",  # Azul
    "#10B981",  # Esmeralda
    "#F59E0B",  # Ámbar
    "#EC4899",  # Rosa
    "#8B5CF6",  # Violeta
    "#06B6D4",  # Cian
    "#F97316",  # Naranja
    "#84CC16",  # Lima
]


class PdfEncryptedError(Exception):
    """Se lanza cuando un PDF requiere contraseña o la proporcionada no es válida."""


class PageRangeError(ValueError):
    """Se lanza cuando la especificación de rango de páginas no es válida."""


@dataclass
class PdfDocumentItem:
    """Representa un PDF añadido a la cola de unión."""

    path: str
    page_count: int
    file_size: int
    color: str
    doc_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    password: Optional[str] = None
    page_range: str = ""
    rotation: int = 0  # Múltiplo de 90: 0, 90, 180, 270
    is_encrypted: bool = False

    @property
    def name(self) -> str:
        return Path(self.path).name

    @property
    def size_label(self) -> str:
        size = float(self.file_size)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024.0 or unit == "GB":
                return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{self.file_size} B"

    def selected_page_indices(self) -> list[int]:
        """Devuelve la lista de índices de página (0-based) según page_range."""
        return parse_page_range(self.page_range, self.page_count)


@dataclass
class PageItem:
    """Representa una página individual en el modo de ordenamiento por páginas."""

    doc_id: str
    page_index: int  # 0-based en el PDF de origen
    rotation: int = 0  # Rotación total aplicada en grados (múltiplo de 90)
    page_uid: str = field(default_factory=lambda: uuid.uuid4().hex)


def parse_page_range(spec: str, total_pages: int) -> list[int]:
    """
    Convierte una cadena de rangos (1-based) a índices 0-based.

    Ejemplos válidos para total_pages=6:
      "" -> [0, 1, 2, 3, 4, 5]
      "1-3, 5" -> [0, 1, 2, 4]
      "4-" -> [3, 4, 5]
      "-2" -> [0, 1]
      "3-1" -> [2, 1, 0]
    """
    cleaned = spec.strip()
    if not cleaned:
        return list(range(total_pages))

    indices: list[int] = []
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    if not parts:
        return list(range(total_pages))

    for part in parts:
        if "-" in part:
            bounds = part.split("-")
            if len(bounds) != 2:
                raise PageRangeError(f"Rango inválido: '{part}'")
            start_s, end_s = bounds[0].strip(), bounds[1].strip()
            if not start_s and not end_s:
                raise PageRangeError(f"Rango inválido: '{part}'")
            try:
                start = int(start_s) if start_s else 1
                end = int(end_s) if end_s else total_pages
            except ValueError as exc:
                raise PageRangeError(f"Número inválido en rango: '{part}'") from exc

            if start < 1 or end < 1 or start > total_pages or end > total_pages:
                raise PageRangeError(
                    f"El rango '{part}' está fuera de límites (1-{total_pages})."
                )
            step = 1 if start <= end else -1
            for page_num in range(start, end + step, step):
                indices.append(page_num - 1)
        else:
            try:
                page_num = int(part)
            except ValueError as exc:
                raise PageRangeError(f"Número de página inválido: '{part}'") from exc
            if page_num < 1 or page_num > total_pages:
                raise PageRangeError(
                    f"La página {page_num} está fuera de límites (1-{total_pages})."
                )
            indices.append(page_num - 1)

    return indices


def load_pdf_info(
    path: str, color_index: int = 0, password: Optional[str] = None
) -> PdfDocumentItem:
    """Abre un PDF, comprueba si tiene contraseña y devuelve sus metadatos."""
    pdf_path = Path(path)
    if not pdf_path.is_file():
        raise FileNotFoundError(f"No se encontró el archivo: {path}")

    file_size = pdf_path.stat().st_size
    doc = pymupdf.open(str(pdf_path))
    try:
        if doc.is_encrypted:
            is_encrypted = True
            if password is None or not doc.authenticate(password):
                raise PdfEncryptedError(
                    f"El archivo '{pdf_path.name}' está protegido con contraseña."
                )
        else:
            is_encrypted = False

        page_count = doc.page_count
        if page_count <= 0:
            raise ValueError(f"El archivo '{pdf_path.name}' no contiene páginas.")
    finally:
        doc.close()

    color = DOC_COLORS[color_index % len(DOC_COLORS)]
    return PdfDocumentItem(
        path=str(pdf_path.resolve()),
        page_count=page_count,
        file_size=file_size,
        color=color,
        password=password,
        is_encrypted=is_encrypted,
    )


def render_page_image(
    path: str,
    page_index: int,
    password: Optional[str] = None,
    rotation: int = 0,
    max_width: int = 120,
    max_height: int = 160,
) -> Image.Image:
    """Renderiza una página de PDF a una imagen PIL ajustada al tamaño máximo."""
    doc = pymupdf.open(path)
    try:
        if doc.is_encrypted and not doc.authenticate(password or ""):
            raise PdfEncryptedError("Contraseña incorrecta o requerida para vista previa.")
        page = doc.load_page(page_index)
        rot = rotation % 360

        rect = page.rect
        pw = rect.width if rot in (0, 180) else rect.height
        ph = rect.height if rot in (0, 180) else rect.width
        scale = min(max_width / max(pw, 1.0), max_height / max(ph, 1.0))
        scale = max(scale, 0.05)

        matrix = pymupdf.Matrix(scale, scale).prerotate(rot)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return img
    finally:
        doc.close()


def _open_pymupdf_doc(
    doc_item: PdfDocumentItem, cache: dict[str, pymupdf.Document]
) -> pymupdf.Document:
    """Abre y cachea un documento PDF en memoria para permitir sobrescritura segura."""
    cached = cache.get(doc_item.doc_id)
    if cached is not None:
        return cached

    raw_bytes = Path(doc_item.path).read_bytes()
    doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
    if doc.is_encrypted and not doc.authenticate(doc_item.password or ""):
        doc.close()
        raise PdfEncryptedError(
            f"No se pudo descifrar '{doc_item.name}' con la contraseña indicada."
        )
    cache[doc_item.doc_id] = doc
    return doc


def _write_atomically(out_doc: pymupdf.Document, output_path: str) -> None:
    """Escribe el PDF final mediante archivo temporal para evitar corrupción si coincide con una entrada."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".unirpdf_", suffix=".pdf", dir=str(out.parent))
    os.close(fd)
    try:
        out_doc.save(tmp_path, garbage=3, deflate=True)
        os.replace(tmp_path, str(out))
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise


def build_page_items_from_docs(docs: list[PdfDocumentItem]) -> list[PageItem]:
    """Construye la lista secuencial de PageItem a partir de los documentos y sus rangos."""
    pages: list[PageItem] = []
    for doc in docs:
        for idx in doc.selected_page_indices():
            pages.append(PageItem(doc_id=doc.doc_id, page_index=idx, rotation=doc.rotation % 360))
    return pages


def merge_by_documents(
    docs: list[PdfDocumentItem],
    output_path: str,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> int:
    """Une los PDFs respetando el orden, rango y rotación de cada documento."""
    page_items = build_page_items_from_docs(docs)
    docs_by_id = {d.doc_id: d for d in docs}
    return merge_by_pages(page_items, docs_by_id, output_path, progress_cb=progress_cb)


def merge_by_pages(
    pages: list[PageItem],
    docs_by_id: dict[str, PdfDocumentItem],
    output_path: str,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> int:
    """Une páginas individuales en el orden exacto proporcionado."""
    if not pages:
        raise ValueError("No hay páginas seleccionadas para unir.")

    out_doc = pymupdf.open()
    doc_cache: dict[str, pymupdf.Document] = {}
    total = len(pages)

    try:
        for step, page_item in enumerate(pages, start=1):
            doc_item = docs_by_id[page_item.doc_id]
            src_doc = _open_pymupdf_doc(doc_item, doc_cache)
            out_doc.insert_pdf(
                src_doc,
                from_page=page_item.page_index,
                to_page=page_item.page_index,
            )
            rot = page_item.rotation % 360
            if rot:
                inserted_page = out_doc[-1]
                inserted_page.set_rotation((inserted_page.rotation + rot) % 360)

            if progress_cb:
                progress_cb(step, total)

        _write_atomically(out_doc, output_path)
    finally:
        out_doc.close()
        for cached_doc in doc_cache.values():
            cached_doc.close()

    return total
