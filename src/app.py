"""Interfaz gráfica moderna para unir, reordenar y personalizar archivos PDF."""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, messagebox
import os
import subprocess
import sys
import threading
import tkinter as tk
from typing import Optional

import customtkinter as ctk
from PIL import Image

from pdf_engine import (
    PageItem,
    PageRangeError,
    PdfDocumentItem,
    PdfEncryptedError,
    build_page_items_from_docs,
    load_pdf_info,
    merge_by_documents,
    merge_by_pages,
    parse_page_range,
    render_page_image,
)

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    HAS_DND = True
except Exception:
    DND_FILES = None
    TkinterDnD = None
    HAS_DND = False


if HAS_DND:

    class _BaseWindow(ctk.CTk, TkinterDnD.DnDWrapper):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.TkdndVersion = TkinterDnD._require(self)

else:

    class _BaseWindow(ctk.CTk):
        pass


def get_resource_path(relative_path: str) -> Path:
    """Devuelve la ruta de un recurso tanto en desarrollo como dentro del ejecutable."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative_path


def open_in_os(path: str) -> None:
    """Abre un archivo o carpeta con la aplicación predeterminada del sistema."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as exc:
        messagebox.showerror("Error al abrir", f"No se pudo abrir:\n{path}\n\n{exc}")


class PasswordDialog(ctk.CTkToplevel):
    """Diálogo modal para introducir la contraseña de un PDF cifrado."""

    def __init__(self, parent: tk.Misc, filename: str, retry: bool = False):
        super().__init__(parent)
        self.title("PDF protegido")
        self.geometry("400x195")
        self.resizable(False, False)
        self.result: Optional[str] = None
        self.transient(parent)
        self.grab_set()

        msg = (
            f"La contraseña para '{filename}' no es correcta.\nInténtalo de nuevo:"
            if retry
            else f"'{filename}' está protegido con contraseña.\nIntroduce la contraseña para abrirlo:"
        )
        ctk.CTkLabel(self, text=msg, justify="left", wraplength=355).pack(
            padx=22, pady=(20, 10), anchor="w"
        )

        self.entry = ctk.CTkEntry(self, show="•", placeholder_text="Contraseña del PDF")
        self.entry.pack(fill="x", padx=22, pady=(0, 16))
        self.entry.focus_set()
        self.entry.bind("<Return>", lambda _e: self._accept())

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=22, pady=(0, 16))

        ctk.CTkButton(
            btn_frame,
            text="Cancelar",
            fg_color="transparent",
            border_width=1,
            width=100,
            command=self._cancel,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            btn_frame,
            text="Desbloquear",
            width=120,
            command=self._accept,
        ).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.after(20, self._center_on_parent, parent)

    def _center_on_parent(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        w = self.winfo_width()
        h = self.winfo_height()
        self.geometry(f"+{px + max(0, (pw - w) // 2)}+{py + max(0, (ph - h) // 2)}")

    def _accept(self) -> None:
        self.result = self.entry.get()
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()


class PreviewDialog(ctk.CTkToplevel):
    """Ventana modal para inspeccionar en grande una o varias páginas de un PDF."""

    def __init__(
        self,
        parent: tk.Misc,
        doc: PdfDocumentItem,
        start_page: int = 0,
        rotation: int = 0,
    ):
        super().__init__(parent)
        self.doc = doc
        self.page_index = max(0, min(start_page, doc.page_count - 1))
        self.rotation = rotation % 360
        self._current_image: Optional[ctk.CTkImage] = None

        self.title(f"Vista previa — {doc.name}")

        # Ajustar el tamaño real en pantalla teniendo en cuenta el escalado DPI de CustomTkinter
        self.update_idletasks()
        scale = max(1.0, float(ctk.ScalingTracker.get_window_scaling(self)))
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()

        # En CustomTkinter, geometry() multiplica (w, h) por el factor de escalado DPI
        avail_h = max(360, int(screen_h * 0.72))
        avail_w = max(340, int(screen_w * 0.48))
        win_h = max(380, min(580, int(avail_h / scale)))
        win_w = max(360, min(500, int(avail_w / scale), int(win_h * 0.85)))
        self._preview_max_w = max(240, win_w - 52)
        self._preview_max_h = max(240, win_h - 130)

        self.geometry(f"{win_w}x{win_h}")
        self.minsize(340, 360)
        self.transient(parent)
        self.grab_set()

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(12, 6))

        short_name = doc.name if len(doc.name) <= 42 else doc.name[:39] + "..."
        self.title_label = ctk.CTkLabel(
            header,
            text=short_name,
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        self.title_label.pack(side="left")

        self.page_label = ctk.CTkLabel(header, text="")
        self.page_label.pack(side="right", padx=(10, 0))

        # Empaquetar los botones antes del área de imagen para garantizar que siempre sean visibles
        controls = ctk.CTkFrame(self, fg_color="transparent")
        controls.pack(side="bottom", fill="x", padx=16, pady=(6, 14))

        self.prev_btn = ctk.CTkButton(
            controls, text="◄ Anterior", width=108, command=self._prev_page
        )
        self.prev_btn.pack(side="left")

        self.next_btn = ctk.CTkButton(
            controls, text="Siguiente ►", width=108, command=self._next_page
        )
        self.next_btn.pack(side="left", padx=(8, 0))

        ctk.CTkButton(
            controls, text="Cerrar", width=90, command=self.destroy
        ).pack(side="right")

        self.img_container = ctk.CTkFrame(self, corner_radius=10)
        self.img_container.pack(fill="both", expand=True, padx=16, pady=6)

        self.img_label = ctk.CTkLabel(self.img_container, text="Cargando...")
        self.img_label.pack(expand=True, padx=10, pady=10)

        self.bind("<Left>", lambda _e: self._prev_page())
        self.bind("<Right>", lambda _e: self._next_page())
        self.bind("<Escape>", lambda _e: self.destroy())

        self._render_current()
        self.after(20, self._center_on_parent, parent, win_w, win_h)

    def _center_on_parent(self, parent: tk.Misc, win_w: int, win_h: int) -> None:
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        phys_w = self.winfo_width()
        phys_h = self.winfo_height()
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        x = px + (pw - phys_w) // 2
        y = py + (ph - phys_h) // 2
        x = max(16, min(x, max(16, sw - phys_w - 16)))
        y = max(16, min(y, max(16, sh - phys_h - 108)))
        self.geometry(f"{win_w}x{win_h}+{x}+{y}")

    def _render_current(self) -> None:
        self.page_label.configure(
            text=f"Página {self.page_index + 1} de {self.doc.page_count} · {self.rotation}°"
        )
        self.prev_btn.configure(state="normal" if self.page_index > 0 else "disabled")
        self.next_btn.configure(
            state="normal" if self.page_index < self.doc.page_count - 1 else "disabled"
        )
        try:
            pil_img = render_page_image(
                self.doc.path,
                self.page_index,
                password=self.doc.password,
                rotation=self.rotation,
                max_width=self._preview_max_w,
                max_height=self._preview_max_h,
            )
            self._current_image = ctk.CTkImage(
                light_image=pil_img, dark_image=pil_img, size=pil_img.size
            )
            self.img_label.configure(image=self._current_image, text="")
        except Exception as exc:
            self.img_label.configure(image=None, text=f"Error al renderizar:\n{exc}")

    def _prev_page(self) -> None:
        if self.page_index > 0:
            self.page_index -= 1
            self._render_current()

    def _next_page(self) -> None:
        if self.page_index < self.doc.page_count - 1:
            self.page_index += 1
            self._render_current()


class SuccessDialog(ctk.CTkToplevel):
    """Diálogo que se muestra al finalizar la unión de PDFs."""

    def __init__(self, parent: tk.Misc, output_path: str, page_count: int):
        super().__init__(parent)
        self.output_path = output_path
        self.title("PDF creado correctamente")
        self.geometry("460x210")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        out_name = Path(output_path).name
        ctk.CTkLabel(
            self,
            text="✓ ¡Listo! Tu PDF se ha unido correctamente",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(padx=24, pady=(22, 8), anchor="w")

        ctk.CTkLabel(
            self,
            text=f"{out_name}\nTotal de páginas: {page_count}",
            justify="left",
            wraplength=410,
            text_color=("gray30", "gray78"),
        ).pack(padx=24, pady=(0, 18), anchor="w")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=24, pady=(0, 18))

        ctk.CTkButton(
            btns,
            text="Abrir PDF",
            width=125,
            command=lambda: (open_in_os(self.output_path), self.destroy()),
        ).pack(side="left")

        ctk.CTkButton(
            btns,
            text="Abrir carpeta",
            width=125,
            fg_color="transparent",
            border_width=1,
            command=lambda: (open_in_os(str(Path(self.output_path).parent)), self.destroy()),
        ).pack(side="left", padx=(10, 0))

        ctk.CTkButton(
            btns,
            text="Cerrar",
            width=90,
            fg_color=("gray75", "gray30"),
            text_color=("gray10", "gray95"),
            command=self.destroy,
        ).pack(side="right")

        self.after(20, self._center_on_parent, parent)

    def _center_on_parent(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        w = self.winfo_width()
        h = self.winfo_height()
        self.geometry(f"+{px + max(0, (pw - w) // 2)}+{py + max(0, (ph - h) // 2)}")


class PdfMergerApp(_BaseWindow):
    """Aplicación principal para unir archivos PDF con interfaz visual."""

    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Unir PDF")
        self.geometry("980x700")
        self.minsize(780, 540)

        self._set_window_icon()

        # Estado principal
        self.documents: list[PdfDocumentItem] = []
        self.page_items: list[PageItem] = []
        self.pages_dirty: bool = False  # True si el usuario editó manualmente el modo por páginas
        self.view_mode: str = "files"  # "files" | "pages"
        self._color_counter: int = 0
        self._merging: bool = False

        # Caché de miniaturas: (doc_id, page_index, rotation, size_tag) -> CTkImage
        self._thumb_cache: dict[tuple[str, int, int, str], ctk.CTkImage] = {}
        self._last_grid_cols: int = 4
        self._range_vars: dict[str, tk.StringVar] = {}
        self._resize_after_id: Optional[str] = None

        self._build_ui()
        self._setup_dnd()
        self._refresh_view()

        self.bind("<Configure>", self._on_window_resize)

    def _set_window_icon(self) -> None:
        if sys.platform.startswith("win"):
            icon_ico = get_resource_path("assets/app_icon.ico")
            if icon_ico.is_file():
                try:
                    self.iconbitmap(str(icon_ico))
                    return
                except Exception:
                    pass
        icon_png = get_resource_path("assets/app_icon.png")
        if icon_png.is_file():
            try:
                self._icon_photo = tk.PhotoImage(file=str(icon_png))
                self.iconphoto(True, self._icon_photo)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Construcción de la interfaz
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        # Cabecera
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(18, 10))

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left")

        ctk.CTkLabel(
            title_box,
            text="Unir PDF",
            font=ctk.CTkFont(size=24, weight="bold"),
        ).pack(anchor="w")

        subtitle = (
            "Añade o arrastra tus PDFs, ordena archivos o páginas sueltas y guarda el resultado."
            if HAS_DND
            else "Añade tus PDFs, ordena archivos o páginas sueltas y guarda el resultado."
        )
        ctk.CTkLabel(
            title_box,
            text=subtitle,
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70"),
        ).pack(anchor="w")

        self.theme_switch = ctk.CTkSegmentedButton(
            header,
            values=["Oscuro", "Claro"],
            command=self._toggle_theme,
            width=140,
        )
        self.theme_switch.set("Oscuro")
        self.theme_switch.pack(side="right", anchor="n")

        # Barra de herramientas
        toolbar = ctk.CTkFrame(self, corner_radius=12)
        toolbar.pack(fill="x", padx=22, pady=(0, 12))

        self.add_btn = ctk.CTkButton(
            toolbar,
            text="＋ Añadir PDFs",
            font=ctk.CTkFont(size=13, weight="bold"),
            height=36,
            width=145,
            command=self._add_files_dialog,
        )
        self.add_btn.pack(side="left", padx=(12, 8), pady=10)

        self.mode_selector = ctk.CTkSegmentedButton(
            toolbar,
            values=["Por archivos", "Por páginas"],
            command=self._on_mode_change,
            height=36,
        )
        self.mode_selector.set("Por archivos")
        self.mode_selector.pack(side="left", padx=6, pady=10)

        # Botones contextuales a la derecha
        self.clear_btn = ctk.CTkButton(
            toolbar,
            text="Limpiar",
            width=82,
            height=34,
            fg_color="transparent",
            border_width=1,
            command=self._clear_all,
        )
        self.clear_btn.pack(side="right", padx=(6, 12), pady=10)

        self.secondary_action_btn = ctk.CTkButton(
            toolbar,
            text="↕ Invertir",
            width=96,
            height=34,
            fg_color=("gray82", "gray28"),
            text_color=("gray10", "gray95"),
            hover_color=("gray74", "gray36"),
            command=self._reverse_order,
        )
        self.secondary_action_btn.pack(side="right", padx=4, pady=10)

        self.sort_or_interleave_btn = ctk.CTkButton(
            toolbar,
            text="A-Z Ordenar",
            width=112,
            height=34,
            fg_color=("gray82", "gray28"),
            text_color=("gray10", "gray95"),
            hover_color=("gray74", "gray36"),
            command=self._sort_or_interleave,
        )
        self.sort_or_interleave_btn.pack(side="right", padx=4, pady=10)

        # Área central con scroll
        self.scroll_area = ctk.CTkScrollableFrame(self, corner_radius=12)
        self.scroll_area.pack(fill="both", expand=True, padx=22, pady=(0, 12))

        # Barra inferior fija
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=22, pady=(0, 18))

        status_col = ctk.CTkFrame(footer, fg_color="transparent")
        status_col.pack(side="left", fill="x", expand=True, padx=(0, 16))

        self.summary_label = ctk.CTkLabel(
            status_col,
            text="0 archivos · 0 páginas",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        )
        self.summary_label.pack(anchor="w")

        self.hint_label = ctk.CTkLabel(
            status_col,
            text="Añade al menos 1 o 2 archivos PDF para comenzar.",
            font=ctk.CTkFont(size=11),
            text_color=("gray40", "gray68"),
            anchor="w",
        )
        self.hint_label.pack(anchor="w")

        self.progress_bar = ctk.CTkProgressBar(status_col, height=8)
        self.progress_bar.set(0)

        self.merge_btn = ctk.CTkButton(
            footer,
            text="Unir y guardar PDF...",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=44,
            width=220,
            command=self._start_merge,
        )
        self.merge_btn.pack(side="right")

    def _setup_dnd(self) -> None:
        if not HAS_DND or DND_FILES is None:
            return
        try:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop_files)
        except Exception:
            pass

    def _on_drop_files(self, event) -> None:
        if self._merging:
            return
        try:
            raw_paths = self.tk.splitlist(event.data)
        except Exception:
            return
        paths = [str(p) for p in raw_paths if str(p).lower().endswith(".pdf")]
        ignored = len(raw_paths) - len(paths)
        if paths:
            self._load_paths(paths)
        if ignored > 0:
            messagebox.showinfo(
                "Archivos omitidos",
                f"Se omitieron {ignored} archivo(s) porque no tienen extensión .pdf.",
            )

    def _on_window_resize(self, event) -> None:
        if event.widget is not self or self.view_mode != "pages" or not self.page_items:
            return
        new_cols = self._calc_grid_columns()
        if new_cols != self._last_grid_cols:
            if self._resize_after_id:
                self.after_cancel(self._resize_after_id)
            self._resize_after_id = self.after(140, self._refresh_view)

    def _calc_grid_columns(self) -> int:
        width = max(self.winfo_width() - 90, 320)
        return max(2, min(7, width // 175))

    # ------------------------------------------------------------------
    # Tema y cambio de modo
    # ------------------------------------------------------------------

    def _toggle_theme(self, value: str) -> None:
        ctk.set_appearance_mode("dark" if value == "Oscuro" else "light")

    def _on_mode_change(self, value: str) -> None:
        new_mode = "files" if value == "Por archivos" else "pages"
        if new_mode == self.view_mode:
            return

        if new_mode == "pages":
            if not self._validate_all_ranges():
                self.mode_selector.set("Por archivos")
                return
            if not self.pages_dirty or not self.page_items:
                self.page_items = build_page_items_from_docs(self.documents)
            self.sort_or_interleave_btn.configure(text="⇄ Intercalar")
            self.secondary_action_btn.configure(text="↺ Restablecer")
        else:
            self.sort_or_interleave_btn.configure(text="A-Z Ordenar")
            self.secondary_action_btn.configure(text="↕ Invertir")

        self.view_mode = new_mode
        self._refresh_view()

    # ------------------------------------------------------------------
    # Carga y gestión de documentos
    # ------------------------------------------------------------------

    def _add_files_dialog(self) -> None:
        if self._merging:
            return
        paths = filedialog.askopenfilenames(
            title="Selecciona los archivos PDF a unir",
            filetypes=[("Archivos PDF", "*.pdf"), ("Todos los archivos", "*.*")],
        )
        if paths:
            self._load_paths(list(paths))

    def _load_paths(self, paths: list[str]) -> None:
        added_docs: list[PdfDocumentItem] = []
        errors: list[str] = []

        for path in paths:
            doc = self._try_load_single_pdf(path)
            if doc is not None:
                added_docs.append(doc)
            elif not Path(path).is_file():
                errors.append(f"No encontrado: {path}")

        if added_docs:
            self.documents.extend(added_docs)
            if self.pages_dirty:
                # Añade las nuevas páginas al final sin perder el orden manual previo
                self.page_items.extend(build_page_items_from_docs(added_docs))
            else:
                self.page_items = build_page_items_from_docs(self.documents)
            self._refresh_view()

        if errors:
            messagebox.showwarning("Algunos archivos no se añadieron", "\n".join(errors))

    def _try_load_single_pdf(self, path: str) -> Optional[PdfDocumentItem]:
        password: Optional[str] = None
        retry = False
        name = Path(path).name
        while True:
            try:
                doc = load_pdf_info(path, color_index=self._color_counter, password=password)
                self._color_counter += 1
                return doc
            except PdfEncryptedError:
                dlg = PasswordDialog(self, name, retry=retry)
                self.wait_window(dlg)
                if dlg.result is None:
                    return None
                password = dlg.result
                retry = True
            except Exception as exc:
                messagebox.showerror(
                    "Error al abrir PDF",
                    f"No se pudo cargar '{name}':\n\n{exc}",
                )
                return None

    def _move_doc(self, index: int, delta: int) -> None:
        new_index = index + delta
        if 0 <= new_index < len(self.documents):
            self.documents[index], self.documents[new_index] = (
                self.documents[new_index],
                self.documents[index],
            )
            self._sync_pages_if_clean()
            self._refresh_view()

    def _duplicate_doc(self, index: int) -> None:
        src = self.documents[index]
        copy_item = PdfDocumentItem(
            path=src.path,
            page_count=src.page_count,
            file_size=src.file_size,
            color=src.color,
            password=src.password,
            page_range=src.page_range,
            rotation=src.rotation,
            is_encrypted=src.is_encrypted,
        )
        self.documents.insert(index + 1, copy_item)
        self._sync_pages_if_clean()
        self._refresh_view()

    def _rotate_doc(self, index: int) -> None:
        doc = self.documents[index]
        doc.rotation = (doc.rotation + 90) % 360
        self._sync_pages_if_clean()
        self._refresh_view()

    def _remove_doc(self, index: int) -> None:
        removed = self.documents.pop(index)
        self._range_vars.pop(removed.doc_id, None)
        self.page_items = [p for p in self.page_items if p.doc_id != removed.doc_id]
        # Limpiar caché de miniaturas del documento eliminado
        keys_to_del = [k for k in self._thumb_cache if k[0] == removed.doc_id]
        for k in keys_to_del:
            del self._thumb_cache[k]
        if not self.documents:
            self.pages_dirty = False
        self._refresh_view()

    def _sync_pages_if_clean(self) -> None:
        if not self.pages_dirty:
            try:
                self.page_items = build_page_items_from_docs(self.documents)
            except PageRangeError:
                pass

    def _sort_or_interleave(self) -> None:
        if not self.documents:
            return
        if self.view_mode == "files":
            self.documents.sort(key=lambda d: d.name.lower())
            self._sync_pages_if_clean()
            self._refresh_view()
        else:
            # Intercalar páginas entre documentos: A1, B1, A2, B2, ...
            if not self._validate_all_ranges():
                return
            per_doc: list[list[PageItem]] = []
            for doc in self.documents:
                indices = doc.selected_page_indices()
                per_doc.append(
                    [PageItem(doc_id=doc.doc_id, page_index=i, rotation=doc.rotation % 360) for i in indices]
                )
            interleaved: list[PageItem] = []
            max_len = max((len(lst) for lst in per_doc), default=0)
            for pos in range(max_len):
                for lst in per_doc:
                    if pos < len(lst):
                        interleaved.append(lst[pos])
            self.page_items = interleaved
            self.pages_dirty = True
            self._refresh_view()

    def _reverse_order(self) -> None:
        if not self.documents:
            return
        if self.view_mode == "files":
            self.documents.reverse()
            self._sync_pages_if_clean()
        else:
            # Restablecer páginas desde la lista de archivos
            if not self._validate_all_ranges():
                return
            self.page_items = build_page_items_from_docs(self.documents)
            self.pages_dirty = False
        self._refresh_view()

    def _clear_all(self) -> None:
        if not self.documents:
            return
        if messagebox.askyesno("Limpiar lista", "¿Quieres quitar todos los PDFs de la lista?"):
            self.documents.clear()
            self.page_items.clear()
            self._range_vars.clear()
            self._thumb_cache.clear()
            self.pages_dirty = False
            self._refresh_view()

    # ------------------------------------------------------------------
    # Gestión de páginas individuales
    # ------------------------------------------------------------------

    def _move_page(self, index: int, delta: int) -> None:
        new_index = index + delta
        if 0 <= new_index < len(self.page_items):
            self.page_items[index], self.page_items[new_index] = (
                self.page_items[new_index],
                self.page_items[index],
            )
            self.pages_dirty = True
            self._refresh_view()

    def _rotate_page(self, index: int) -> None:
        self.page_items[index].rotation = (self.page_items[index].rotation + 90) % 360
        self.pages_dirty = True
        self._refresh_view()

    def _remove_page(self, index: int) -> None:
        self.page_items.pop(index)
        self.pages_dirty = True
        self._refresh_view()

    # ------------------------------------------------------------------
    # Miniaturas y vista previa
    # ------------------------------------------------------------------

    def _get_thumbnail(
        self, doc: PdfDocumentItem, page_index: int, rotation: int, tag: str
    ) -> Optional[ctk.CTkImage]:
        rot = rotation % 360
        key = (doc.doc_id, page_index, rot, tag)
        if key in self._thumb_cache:
            return self._thumb_cache[key]

        max_w, max_h = (64, 86) if tag == "doc" else (112, 148)
        try:
            pil_img: Image.Image = render_page_image(
                doc.path,
                page_index,
                password=doc.password,
                rotation=rot,
                max_width=max_w,
                max_height=max_h,
            )
            ctk_img = ctk.CTkImage(
                light_image=pil_img, dark_image=pil_img, size=pil_img.size
            )
            self._thumb_cache[key] = ctk_img
            return ctk_img
        except Exception:
            return None

    def _open_preview(self, doc: PdfDocumentItem, page_index: int = 0, rotation: int = 0) -> None:
        PreviewDialog(self, doc, start_page=page_index, rotation=rotation)

    # ------------------------------------------------------------------
    # Renderizado de la lista / cuadrícula
    # ------------------------------------------------------------------

    def _refresh_view(self) -> None:
        for widget in self.scroll_area.winfo_children():
            widget.destroy()

        if not self.documents:
            self._render_empty_state()
            self._update_summary()
            return

        if self.view_mode == "files":
            self._render_files_view()
        else:
            self._render_pages_view()

        self._update_summary()

    def _render_empty_state(self) -> None:
        box = ctk.CTkFrame(self.scroll_area, fg_color="transparent")
        box.pack(expand=True, pady=120)

        ctk.CTkLabel(
            box,
            text="📄",
            font=ctk.CTkFont(size=48),
        ).pack(pady=(0, 8))

        title = (
            "Arrastra tus PDFs aquí"
            if HAS_DND
            else "No hay archivos PDF todavía"
        )
        ctk.CTkLabel(
            box,
            text=title,
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(pady=(0, 6))

        ctk.CTkLabel(
            box,
            text="o pulsa el botón para seleccionar 2 o más archivos PDF.\nDespués podrás cambiar el orden, elegir páginas o rotarlas.",
            font=ctk.CTkFont(size=13),
            text_color=("gray40", "gray70"),
            justify="center",
        ).pack(pady=(0, 18))

        ctk.CTkButton(
            box,
            text="Seleccionar archivos PDF",
            height=40,
            width=210,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._add_files_dialog,
        ).pack()

    def _render_files_view(self) -> None:
        total_docs = len(self.documents)
        for idx, doc in enumerate(self.documents):
            card = ctk.CTkFrame(
                self.scroll_area,
                corner_radius=10,
                fg_color=("gray92", "gray20"),
            )
            card.pack(fill="x", padx=8, pady=6)

            # Franja lateral de color identificador
            stripe = ctk.CTkFrame(card, width=8, corner_radius=4, fg_color=doc.color)
            stripe.pack(side="left", fill="y", padx=(4, 10), pady=8)

            # Número de orden
            ctk.CTkLabel(
                card,
                text=f"#{idx + 1}",
                font=ctk.CTkFont(size=15, weight="bold"),
                width=34,
                text_color=doc.color,
            ).pack(side="left", padx=(0, 6))

            # Miniatura clicable
            thumb = self._get_thumbnail(doc, 0, doc.rotation, "doc")
            thumb_btn = ctk.CTkButton(
                card,
                text="" if thumb else "PDF",
                image=thumb,
                width=70,
                height=92,
                corner_radius=6,
                fg_color=("gray82", "gray14"),
                hover_color=("gray75", "gray26"),
                command=lambda d=doc: self._open_preview(d, 0, d.rotation),
            )
            thumb_btn.pack(side="left", pady=8, padx=(0, 14))

            # Columna de información + rango
            info = ctk.CTkFrame(card, fg_color="transparent")
            info.pack(side="left", fill="both", expand=True, pady=10)

            lock_badge = " 🔒" if doc.is_encrypted else ""
            ctk.CTkLabel(
                info,
                text=f"{doc.name}{lock_badge}",
                font=ctk.CTkFont(size=14, weight="bold"),
                anchor="w",
            ).pack(fill="x")

            meta_label = ctk.CTkLabel(
                info,
                text=self._doc_meta_text(doc),
                font=ctk.CTkFont(size=12),
                text_color=("gray38", "gray70"),
                anchor="w",
            )
            meta_label.pack(fill="x", pady=(1, 6))

            # Fila de controles de rango y rotación
            options_row = ctk.CTkFrame(info, fg_color="transparent")
            options_row.pack(fill="x")

            ctk.CTkLabel(
                options_row,
                text="Páginas:",
                font=ctk.CTkFont(size=12),
            ).pack(side="left", padx=(0, 6))

            if doc.doc_id not in self._range_vars:
                self._range_vars[doc.doc_id] = tk.StringVar(value=doc.page_range)
            range_var = self._range_vars[doc.doc_id]

            range_entry = ctk.CTkEntry(
                options_row,
                textvariable=range_var,
                width=145,
                height=30,
                placeholder_text=f"Todas (1-{doc.page_count})",
            )
            range_entry.pack(side="left")

            def _on_range_change(
                _event=None, d=doc, v=range_var, lbl=meta_label, entry=range_entry
            ):
                d.page_range = v.get()
                try:
                    d.selected_page_indices()
                    entry.configure(border_color=("gray65", "gray35"))
                    lbl.configure(
                        text=self._doc_meta_text(d),
                        text_color=("gray38", "gray70"),
                    )
                    self._sync_pages_if_clean()
                except PageRangeError as err:
                    entry.configure(border_color="#EF4444")
                    lbl.configure(text=str(err), text_color="#EF4444")
                self._update_summary()

            range_entry.bind("<KeyRelease>", _on_range_change)
            range_entry.bind("<FocusOut>", _on_range_change)

            ctk.CTkButton(
                options_row,
                text=f"↻ {doc.rotation}°",
                width=74,
                height=30,
                fg_color=("gray80", "gray28"),
                text_color=("gray10", "gray95"),
                hover_color=("gray72", "gray36"),
                command=lambda i=idx: self._rotate_doc(i),
            ).pack(side="left", padx=(10, 0))

            ctk.CTkButton(
                options_row,
                text="👁 Ver",
                width=68,
                height=30,
                fg_color="transparent",
                border_width=1,
                command=lambda d=doc: self._open_preview(d, 0, d.rotation),
            ).pack(side="left", padx=(8, 0))

            # Botones de orden y acciones a la derecha
            actions = ctk.CTkFrame(card, fg_color="transparent")
            actions.pack(side="right", padx=(10, 14), pady=10)

            up_btn = ctk.CTkButton(
                actions,
                text="▲",
                width=36,
                height=32,
                fg_color=("gray80", "gray28"),
                text_color=("gray10", "gray95"),
                state="normal" if idx > 0 else "disabled",
                command=lambda i=idx: self._move_doc(i, -1),
            )
            up_btn.grid(row=0, column=0, padx=3, pady=3)

            down_btn = ctk.CTkButton(
                actions,
                text="▼",
                width=36,
                height=32,
                fg_color=("gray80", "gray28"),
                text_color=("gray10", "gray95"),
                state="normal" if idx < total_docs - 1 else "disabled",
                command=lambda i=idx: self._move_doc(i, 1),
            )
            down_btn.grid(row=1, column=0, padx=3, pady=3)

            ctk.CTkButton(
                actions,
                text="⧉",
                width=36,
                height=32,
                fg_color=("gray80", "gray28"),
                text_color=("gray10", "gray95"),
                command=lambda i=idx: self._duplicate_doc(i),
            ).grid(row=0, column=1, padx=3, pady=3)

            ctk.CTkButton(
                actions,
                text="✕",
                width=36,
                height=32,
                fg_color="#DC2626",
                hover_color="#B91C1C",
                command=lambda i=idx: self._remove_doc(i),
            ).grid(row=1, column=1, padx=3, pady=3)

    def _render_pages_view(self) -> None:
        docs_by_id = {d.doc_id: d for d in self.documents}

        if not self.page_items:
            ctk.CTkLabel(
                self.scroll_area,
                text="Has quitado todas las páginas.\nPulsa '↺ Restablecer' para recuperarlas desde la lista de archivos.",
                font=ctk.CTkFont(size=14),
                justify="center",
            ).pack(pady=90)
            return

        cols = self._calc_grid_columns()
        self._last_grid_cols = cols

        grid = ctk.CTkFrame(self.scroll_area, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=6, pady=6)
        for c in range(cols):
            grid.grid_columnconfigure(c, weight=1)

        total_pages = len(self.page_items)
        for idx, pitem in enumerate(self.page_items):
            doc = docs_by_id.get(pitem.doc_id)
            if doc is None:
                continue

            row = idx // cols
            col = idx % cols

            card = ctk.CTkFrame(
                grid,
                corner_radius=10,
                fg_color=("gray92", "gray20"),
                width=155,
            )
            card.grid(row=row, column=col, padx=6, pady=6, sticky="n")

            # Etiqueta superior con color del documento
            short_name = doc.name if len(doc.name) <= 18 else doc.name[:15] + "..."
            badge = ctk.CTkLabel(
                card,
                text=f" {idx + 1}. {short_name} · p.{pitem.page_index + 1} ",
                font=ctk.CTkFont(size=10, weight="bold"),
                fg_color=doc.color,
                text_color="white",
                corner_radius=6,
                height=22,
            )
            badge.pack(fill="x", padx=6, pady=(6, 4))

            # Miniatura de página clicable
            thumb = self._get_thumbnail(doc, pitem.page_index, pitem.rotation, "page")
            ctk.CTkButton(
                card,
                text="" if thumb else f"Pág. {pitem.page_index + 1}",
                image=thumb,
                width=126,
                height=156,
                corner_radius=6,
                fg_color=("gray82", "gray14"),
                hover_color=("gray75", "gray26"),
                command=lambda d=doc, pi=pitem.page_index, r=pitem.rotation: self._open_preview(
                    d, pi, r
                ),
            ).pack(padx=8, pady=2)

            # Botones de control de página
            bar = ctk.CTkFrame(card, fg_color="transparent")
            bar.pack(fill="x", padx=6, pady=(4, 6))

            ctk.CTkButton(
                bar,
                text="◄",
                width=30,
                height=26,
                fg_color=("gray80", "gray28"),
                text_color=("gray10", "gray95"),
                state="normal" if idx > 0 else "disabled",
                command=lambda i=idx: self._move_page(i, -1),
            ).pack(side="left", padx=1)

            ctk.CTkButton(
                bar,
                text="↻",
                width=30,
                height=26,
                fg_color=("gray80", "gray28"),
                text_color=("gray10", "gray95"),
                command=lambda i=idx: self._rotate_page(i),
            ).pack(side="left", padx=1)

            ctk.CTkButton(
                bar,
                text="►",
                width=30,
                height=26,
                fg_color=("gray80", "gray28"),
                text_color=("gray10", "gray95"),
                state="normal" if idx < total_pages - 1 else "disabled",
                command=lambda i=idx: self._move_page(i, 1),
            ).pack(side="left", padx=1)

            ctk.CTkButton(
                bar,
                text="✕",
                width=30,
                height=26,
                fg_color="#DC2626",
                hover_color="#B91C1C",
                command=lambda i=idx: self._remove_page(i),
            ).pack(side="right", padx=1)

    def _doc_meta_text(self, doc: PdfDocumentItem) -> str:
        base = f"{doc.page_count} pág. · {doc.size_label}"
        spec = doc.page_range.strip()
        if not spec:
            return base
        indices = parse_page_range(spec, doc.page_count)
        return f"{base} · Seleccionadas: {len(indices)}"

    def _validate_all_ranges(self) -> bool:
        for doc in self.documents:
            try:
                doc.selected_page_indices()
            except PageRangeError as err:
                messagebox.showerror(
                    "Rango de páginas inválido",
                    f"Revisa el rango de '{doc.name}':\n\n{err}",
                )
                return False
        return True

    def _update_summary(self) -> None:
        num_docs = len(self.documents)
        if num_docs == 0:
            self.summary_label.configure(text="0 archivos · 0 páginas")
            self.hint_label.configure(text="Añade al menos 1 o 2 archivos PDF para comenzar.")
            self.merge_btn.configure(state="disabled")
            return

        if self.view_mode == "pages" or self.pages_dirty:
            total_pages = len(self.page_items)
            custom_note = (
                "Orden personalizado por páginas."
                if self.pages_dirty
                else "Puedes reordenar páginas individuales con ◄ y ►."
            )
            self.summary_label.configure(
                text=f"{num_docs} archivo(s) · {total_pages} página(s) resultantes"
            )
            self.hint_label.configure(text=custom_note)
            self.merge_btn.configure(
                state="normal" if (total_pages > 0 and not self._merging) else "disabled"
            )
        else:
            total_pages = 0
            has_error = False
            for doc in self.documents:
                try:
                    total_pages += len(doc.selected_page_indices())
                except PageRangeError:
                    has_error = True
            if has_error:
                self.summary_label.configure(text=f"{num_docs} archivo(s) · Revisa los rangos")
                self.hint_label.configure(
                    text="Hay un rango inválido marcado en rojo (ejemplo válido: 1-3, 5)."
                )
                self.merge_btn.configure(state="disabled")
            else:
                self.summary_label.configure(
                    text=f"{num_docs} archivo(s) · {total_pages} página(s) resultantes"
                )
                self.hint_label.configure(
                    text="Usa ▲ ▼ para cambiar el orden o cambia a 'Por páginas' para mezclar hojas sueltas."
                )
                self.merge_btn.configure(
                    state="normal" if (total_pages > 0 and not self._merging) else "disabled"
                )

    # ------------------------------------------------------------------
    # Unión y guardado
    # ------------------------------------------------------------------

    def _start_merge(self) -> None:
        if self._merging or not self.documents:
            return

        use_pages = self.view_mode == "pages" or self.pages_dirty
        if not use_pages and not self._validate_all_ranges():
            return

        default_name = (
            f"{Path(self.documents[0].path).stem}_unido.pdf"
            if len(self.documents) >= 1
            else "resultado_unido.pdf"
        )
        initial_dir = str(Path(self.documents[0].path).parent)
        output_path = filedialog.asksaveasfilename(
            title="Guardar PDF unido como...",
            defaultextension=".pdf",
            initialdir=initial_dir,
            initialfile=default_name,
            filetypes=[("Archivo PDF", "*.pdf")],
        )
        if not output_path:
            return

        self._merging = True
        self.merge_btn.configure(state="disabled", text="Uniendo...")
        self.add_btn.configure(state="disabled")
        self.progress_bar.pack(fill="x", pady=(6, 0))
        self.progress_bar.set(0)

        docs_snapshot = list(self.documents)
        pages_snapshot = list(self.page_items)
        docs_by_id = {d.doc_id: d for d in docs_snapshot}

        def progress_cb(done: int, total: int) -> None:
            ratio = done / max(total, 1)
            self.after(0, lambda r=ratio, d=done, t=total: self._update_progress(r, d, t))

        def worker() -> None:
            try:
                if use_pages:
                    count = merge_by_pages(
                        pages_snapshot, docs_by_id, output_path, progress_cb=progress_cb
                    )
                else:
                    count = merge_by_documents(
                        docs_snapshot, output_path, progress_cb=progress_cb
                    )
                self.after(0, lambda: self._on_merge_success(output_path, count))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_merge_error(e))

        threading.Thread(target=worker, daemon=True).start()

    def _update_progress(self, ratio: float, done: int, total: int) -> None:
        self.progress_bar.set(ratio)
        self.hint_label.configure(text=f"Procesando página {done} de {total}...")

    def _finish_merge_ui(self) -> None:
        self._merging = False
        self.progress_bar.pack_forget()
        self.merge_btn.configure(text="Unir y guardar PDF...")
        self.add_btn.configure(state="normal")
        self._update_summary()

    def _on_merge_success(self, output_path: str, count: int) -> None:
        self._finish_merge_ui()
        SuccessDialog(self, output_path, count)

    def _on_merge_error(self, exc: Exception) -> None:
        self._finish_merge_ui()
        messagebox.showerror("Error al unir PDFs", f"No se pudo crear el archivo:\n\n{exc}")


def main() -> None:
    app = PdfMergerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
