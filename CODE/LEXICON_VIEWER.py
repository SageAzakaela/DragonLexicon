#!/usr/bin/env python3
"""Standalone viewer/exporter for dragon_lexicon.json.

This utility shows the lexicon entries in a simple table, provides
search/sort controls, and can export the currently filtered view to TXT or RTF.
"""

from __future__ import annotations

import json
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
from typing import Any, Dict, List

DATA_FILE = Path(__file__).with_name("dragon_lexicon.json")

Entry = Dict[str, Any]


class LexiconViewer:
    """GUI application that displays lexicon entries."""

    def __init__(self, master: tk.Tk) -> None:
        self.master = master
        self.master.title("Dragon Lexicon Viewer")
        self.master.geometry("900x600")

        self.entries: List[Entry] = []
        self.filtered_entries: List[Entry] = []

        self.search_var = tk.StringVar()
        self.type_var = tk.StringVar(value="All Types")
        self.sort_options = {
            "Headword": "headword",
            "Dragon": "dragon",
            "English": "english_gloss",
            "Category": "category",
            "Type": "type",
            "Created": "created_at",
        }
        self.sort_var = tk.StringVar(value="Headword")
        self.sort_ascending = True

        self._tree_items: Dict[str, Entry] = {}
        self.type_combo: ttk.Combobox | None = None
        self.root_lookup: Dict[str, Entry] = {}
        self.morpheme_index: Dict[str, List[Entry]] = {}

        self._setup_theme()
        self._build_layout()
        self._load_entries()
        self._apply_filter()

    # ------------------------------------------------------------------
    def _setup_theme(self) -> None:
        self.bg_color = "#181a1f"
        self.panel_color = "#1f2329"
        self.accent_color = "#4fc3f7"
        self.text_color = "#f3f3f3"
        self.border_color = "#2e3640"
        self.type_colors = {
            "syllable": "#ff5fd1",
            "word": "#7fd3ff",
            "phrase": "#9dff57",
            "rule": "#ffffff",
            "corpus": "#fff5a3",
        }

        self.master.configure(bg=self.bg_color)

        self.style = ttk.Style()
        self.style.theme_use("clam")

        common_kwargs = {"background": self.panel_color, "foreground": self.text_color}
        for style_name in ("TFrame", "TLabelframe", "TLabelframe.Label", "TLabel"):
            self.style.configure(style_name, **common_kwargs)

        self.style.configure(
            "Header.TLabel",
            background=self.panel_color,
            foreground=self.text_color,
            font=("Segoe UI", 12, "bold"),
        )

        self.style.configure(
            "TButton",
            background=self.panel_color,
            foreground=self.text_color,
            padding=6,
            borderwidth=0,
        )
        self.style.map(
            "TButton",
            background=[("active", "#2c313a")],
            foreground=[("disabled", "#7d7d7d")],
        )

        entry_kwargs = {
            "fieldbackground": "#111419",
            "foreground": self.text_color,
            "insertcolor": self.text_color,
            "bordercolor": self.border_color,
        }
        self.style.configure("TEntry", **entry_kwargs)
        self.style.configure(
            "TCombobox",
            fieldbackground="#111419",
            foreground=self.text_color,
            background="#111419",
        )
        self.style.map(
            "TCombobox",
            fieldbackground=[("readonly", "#111419")],
            foreground=[("readonly", self.text_color)],
        )

        self.style.configure(
            "Dark.Treeview",
            background="#1a1d24",
            fieldbackground="#1a1d24",
            foreground=self.text_color,
            rowheight=24,
            borderwidth=0,
        )
        self.style.configure(
            "Dark.Treeview.Heading",
            background="#242833",
            foreground=self.text_color,
            relief="flat",
        )
        self.style.map(
            "Dark.Treeview",
            background=[("selected", self.accent_color)],
            foreground=[("selected", "#0d1117")],
        )

    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        control_frame = ttk.Frame(self.master, padding=(14, 12))
        control_frame.grid(row=0, column=0, sticky="ew")

        ttk.Label(control_frame, text="Search:").grid(row=0, column=0, sticky="w")
        search_entry = ttk.Entry(control_frame, textvariable=self.search_var, width=35)
        search_entry.grid(row=0, column=1, padx=(6, 8), sticky="we")
        search_entry.bind("<Return>", lambda _event: self._apply_filter())

        ttk.Button(control_frame, text="Clear", command=self._clear_search).grid(
            row=0, column=2, padx=(0, 10)
        )

        ttk.Label(control_frame, text="Sort by:").grid(row=0, column=3, sticky="e")
        sort_combo = ttk.Combobox(
            control_frame,
            textvariable=self.sort_var,
            values=list(self.sort_options.keys()),
            state="readonly",
            width=14,
        )
        sort_combo.grid(row=0, column=4, padx=(6, 6))
        sort_combo.bind("<<ComboboxSelected>>", lambda _event: self._apply_filter())

        self.sort_button = ttk.Button(
            control_frame,
            text="Ascending",
            command=self._toggle_sort_direction,
            width=12,
        )
        self.sort_button.grid(row=0, column=5, padx=(0, 10))

        ttk.Label(control_frame, text="Filter Type:").grid(row=0, column=6, sticky="e")
        self.type_combo = ttk.Combobox(
            control_frame,
            textvariable=self.type_var,
            values=["All Types"],
            state="readonly",
            width=16,
        )
        self.type_combo.grid(row=0, column=7, sticky="w")

        control_frame.columnconfigure(1, weight=1)

        paned = ttk.Panedwindow(self.master, orient="horizontal")
        paned.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))

        table_frame = ttk.Frame(paned, padding=(0, 0, 10, 0))
        detail_frame = ttk.Frame(paned, padding=(10, 0, 0, 0))
        paned.add(table_frame, weight=3)
        paned.add(detail_frame, weight=2)

        columns = ("headword", "type", "english", "roots", "tags")
        self.tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            height=18,
            style="Dark.Treeview",
        )
        headings = {
            "headword": "Headword",
            "type": "Type",
            "english": "English / Gloss",
            "roots": "Roots",
            "tags": "Tags",
        }
        widths = {"headword": 170, "type": 90, "english": 330, "roots": 210, "tags": 160}
        for col in columns:
            self.tree.heading(col, text=headings[col])
            self.tree.column(col, width=widths[col], anchor="w")

        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)

        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        detail_frame.columnconfigure(0, weight=1)
        self.detail_header = ttk.Label(
            detail_frame,
            text="Select an entry",
            style="Header.TLabel",
            anchor="w",
        )
        self.detail_header.grid(row=0, column=0, sticky="w", pady=(0, 8))

        right_paned = ttk.Panedwindow(detail_frame, orient="vertical")
        right_paned.grid(row=1, column=0, sticky="nsew")

        detail_panel = ttk.Frame(right_paned, padding=(0, 0, 0, 6))
        roots_panel = ttk.LabelFrame(right_paned, text="Roots", padding=(8, 8))
        related_panel = ttk.LabelFrame(right_paned, text="Related Entries", padding=(8, 8))
        right_paned.add(detail_panel, weight=3)
        right_paned.add(roots_panel, weight=2)
        right_paned.add(related_panel, weight=2)

        self.detail_text = tk.Text(
            detail_panel,
            height=10,
            wrap="word",
            bg=self.panel_color,
            fg=self.text_color,
            insertbackground=self.text_color,
            relief="flat",
            highlightthickness=1,
            highlightcolor=self.border_color,
            highlightbackground=self.border_color,
            padx=10,
            pady=10,
        )
        self.detail_text.pack(fill="both", expand=True)
        self.detail_text.configure(state="disabled")

        self.root_info_text = tk.Text(
            roots_panel,
            height=6,
            wrap="word",
            bg=self.panel_color,
            fg=self.text_color,
            insertbackground=self.text_color,
            relief="flat",
            highlightthickness=1,
            highlightcolor=self.border_color,
            highlightbackground=self.border_color,
            padx=8,
            pady=6,
        )
        self.root_info_text.pack(fill="both", expand=True)
        self.root_info_text.configure(state="disabled")

        self.related_entries_list = tk.Listbox(
            related_panel,
            height=5,
            bg=self.panel_color,
            fg=self.text_color,
            selectbackground=self.accent_color,
            selectforeground="#0d1117",
            activestyle="none",
            highlightthickness=1,
            highlightcolor=self.border_color,
            relief="flat",
        )
        self.related_entries_list.pack(fill="both", expand=True)
        self.related_entries_list.bind("<Double-Button-1>", self._on_related_double_click)
        self.related_entry_refs: List[Entry] = []

        button_frame = ttk.Frame(detail_frame)
        button_frame.grid(row=2, column=0, sticky="w", pady=(10, 0))
        ttk.Button(button_frame, text="Export to TXT", command=self.export_txt).pack(
            side="left", padx=(0, 10)
        )
        ttk.Button(button_frame, text="Export to RTF", command=self.export_rtf).pack(
            side="left"
        )

        detail_frame.rowconfigure(1, weight=1)

        self.master.columnconfigure(0, weight=1)
        self.master.rowconfigure(1, weight=1)

        self.search_var.trace_add("write", lambda *_: self._apply_filter())
        self.type_var.trace_add("write", lambda *_: self._apply_filter())

    # ------------------------------------------------------------------
    def _load_entries(self) -> None:
        if not DATA_FILE.exists():
            messagebox.showerror(
                "Missing File", f"Could not find {DATA_FILE.name} in {DATA_FILE.parent}"
            )
            return
        try:
            with DATA_FILE.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            messagebox.showerror("Invalid JSON", f"Failed to parse JSON: {exc}")
            return
        self.entries = data.get("entries", [])
        self._build_indexes()
        self._populate_type_filter()

    # ------------------------------------------------------------------
    def _populate_type_filter(self) -> None:
        types = sorted(
            {
                (entry.get("type") or "").strip()
                for entry in self.entries
                if (entry.get("type") or "").strip()
            }
        )
        values = ["All Types"] + types
        if self.type_combo is not None:
            self.type_combo["values"] = values
        if self.type_var.get() not in values:
            self.type_var.set("All Types")

    # ------------------------------------------------------------------
    def _build_indexes(self) -> None:
        self.root_lookup = {}
        self.morpheme_index = {}
        for entry in self.entries:
            etype = (entry.get("type") or "").lower()
            if etype == "syllable":
                for key in self._root_keys_for_entry(entry):
                    if key:
                        self.root_lookup[key] = entry

            for root in self._morpheme_list(entry):
                key = self._normalize_root_key(root)
                if not key:
                    continue
                self.morpheme_index.setdefault(key, []).append(entry)

    # ------------------------------------------------------------------
    @staticmethod
    def _normalize_root_key(text: str) -> str:
        return "".join(ch.lower() for ch in text if ch.isalpha())

    # ------------------------------------------------------------------
    def _root_keys_for_entry(self, entry: Entry) -> List[str]:
        keys = []
        for candidate in [entry.get("headword", ""), entry.get("id", "")]:
            if candidate:
                keys.append(self._normalize_root_key(candidate))
        return [k for k in keys if k]

    # ------------------------------------------------------------------
    def _clear_search(self) -> None:
        self.search_var.set("")

    # ------------------------------------------------------------------
    def _toggle_sort_direction(self) -> None:
        self.sort_ascending = not self.sort_ascending
        self.sort_button.config(text="Ascending" if self.sort_ascending else "Descending")
        self._apply_filter()

    # ------------------------------------------------------------------
    def _apply_filter(self) -> None:
        term = self.search_var.get().strip().lower()
        entries = self.entries
        if term:
            entries = [e for e in entries if self._entry_matches(e, term)]
        type_filter = self.type_var.get()
        if type_filter and type_filter != "All Types":
            entries = [
                e for e in entries if (e.get("type") or "").strip() == type_filter
            ]
        sort_key = self.sort_options.get(self.sort_var.get(), "headword")
        entries = sorted(
            entries,
            key=lambda entry: self._sort_value(entry, sort_key),
            reverse=not self.sort_ascending,
        )
        self.filtered_entries = entries
        self._refresh_tree()

    # ------------------------------------------------------------------
    @staticmethod
    def _sort_value(entry: Entry, key: str) -> Any:
        value = entry.get(key)
        if isinstance(value, str):
            return value.lower()
        if value is None:
            return ""
        return value

    # ------------------------------------------------------------------
    @staticmethod
    def _morpheme_list(entry: Entry) -> List[str]:
        raw = entry.get("morphemes", [])
        if isinstance(raw, list):
            items = raw
        elif isinstance(raw, str):
            items = [raw]
        elif raw is None:
            items = []
        else:
            items = [raw]

        cleaned: List[str] = []
        for item in items:
            text = str(item).strip()
            if text:
                cleaned.append(text)
        return cleaned

    # ------------------------------------------------------------------
    @staticmethod
    def _entry_matches(entry: Entry, term: str) -> bool:
        fields = [
            entry.get("headword", ""),
            entry.get("dragon", ""),
            entry.get("dragon_middle", ""),
            entry.get("dragon_low", ""),
            entry.get("english_gloss", ""),
            entry.get("english", ""),
            entry.get("notes", ""),
            entry.get("id", ""),
            entry.get("type", ""),
            entry.get("created_at", ""),
            " ".join(entry.get("tags", [])),
            " ".join(LexiconViewer._morpheme_list(entry)),
        ]
        for example in entry.get("examples", []) or []:
            if isinstance(example, dict):
                fields.extend([example.get("dragon", ""), example.get("english", "")])
            else:
                fields.append(str(example))
        haystack = " ".join(f.lower() for f in fields if f)
        return term in haystack

    # ------------------------------------------------------------------
    def _refresh_tree(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._tree_items.clear()

        for idx, entry in enumerate(self.filtered_entries):
            iid = f"entry_{idx}"
            self._tree_items[iid] = entry
            headword = entry.get("headword") or entry.get("dragon") or entry.get("id") or "?"
            english = entry.get("english_gloss") or entry.get("english") or ""
            tags = ", ".join(entry.get("tags", []))
            etype = (entry.get("type") or "").title()
            roots = " + ".join(self._morpheme_list(entry))
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(headword, etype, english, roots, tags),
            )
            entry_type = (entry.get("type") or "").lower()
            color = self.type_colors.get(entry_type, self.text_color)
            self.tree.tag_configure(entry_type, foreground=color)
            self.tree.item(iid, tags=(entry_type,))
        self._render_details(None)

    # ------------------------------------------------------------------
    def _on_tree_select(self, _event: Any) -> None:
        selection = self.tree.selection()
        if not selection:
            self._render_details(None)
            return
        iid = selection[0]
        entry = self._tree_items.get(iid)
        self._render_details(entry)

    # ------------------------------------------------------------------
    def _render_details(self, entry: Entry | None) -> None:
        self.detail_text.configure(state="normal")
        self.detail_text.delete("1.0", tk.END)
        if not entry:
            if hasattr(self, "detail_header"):
                self.detail_header.config(text="Select an entry", foreground=self.text_color)
            self.detail_text.insert(tk.END, "Select an entry to see details.")
            self.detail_text.configure(state="disabled")
            self._update_root_panels(None)
            return

        head = entry.get("headword") or entry.get("dragon") or entry.get("id") or "?"
        etype = (entry.get("type") or "").title()
        category = entry.get("category") or entry.get("semantic_group") or ""
        header_text = f"{head} [{etype}]"
        if category:
            header_text += f" · {category}"
        if hasattr(self, "detail_header"):
            entry_type = (entry.get("type") or "").lower()
            color = self.type_colors.get(entry_type, self.text_color)
            self.detail_header.config(text=header_text, foreground=color)

        lines = self._format_entry_lines(entry)
        self.detail_text.insert(tk.END, "\n".join(lines))
        self.detail_text.configure(state="disabled")
        self._update_root_panels(entry)

    # ------------------------------------------------------------------
    def _update_root_panels(self, entry: Entry | None) -> None:
        self.root_info_text.configure(state="normal")
        self.root_info_text.delete("1.0", tk.END)
        self.related_entries_list.delete(0, tk.END)
        self.related_entry_refs = []

        if not entry:
            self.root_info_text.insert(tk.END, "Select an entry to see root details.")
            self.root_info_text.configure(state="disabled")
            return

        roots = self._morpheme_list(entry)
        if roots:
            for root in roots:
                key = self._normalize_root_key(root)
                root_entry = self.root_lookup.get(key)
                if root_entry:
                    gloss = root_entry.get("english_gloss") or root_entry.get("english") or ""
                    display_name = root_entry.get("headword") or root
                    self.root_info_text.insert(tk.END, f"{display_name}: {gloss}\n")
                else:
                    self.root_info_text.insert(tk.END, f"{root}: (no root entry)\n")
        else:
            self.root_info_text.insert(tk.END, "No roots recorded.")

        self.root_info_text.configure(state="disabled")

        related_entries: List[Entry] = []
        seen_ids = {entry.get("id")}
        for root in roots:
            key = self._normalize_root_key(root)
            for candidate in self.morpheme_index.get(key, []):
                cid = candidate.get("id") or id(candidate)
                if cid in seen_ids:
                    continue
                seen_ids.add(cid)
                related_entries.append(candidate)

        if not related_entries:
            self.related_entries_list.insert(tk.END, "No related entries.")
            self.related_entries_list.itemconfig(0, foreground=self.text_color)
            return

        related_entries.sort(key=lambda e: (e.get("headword") or e.get("dragon") or e.get("id") or "").lower())
        self.related_entry_refs = related_entries
        for idx, item in enumerate(related_entries):
            head = item.get("headword") or item.get("dragon") or item.get("id") or "?"
            gloss = item.get("english_gloss") or item.get("english") or ""
            etype = (item.get("type") or "").title()
            display = f"[{etype}] {head}"
            if gloss:
                display += f" - {gloss}"
            self.related_entries_list.insert(tk.END, display)
            color = self.type_colors.get((item.get("type") or "").lower(), self.text_color)
            self.related_entries_list.itemconfig(idx, foreground=color)

    # ------------------------------------------------------------------
    def _on_related_double_click(self, _event: Any) -> None:
        selection = self.related_entries_list.curselection()
        if not selection or not self.related_entry_refs:
            return
        index = selection[0]
        if index >= len(self.related_entry_refs):
            return
        entry = self.related_entry_refs[index]
        self._focus_entry(entry)

    # ------------------------------------------------------------------
    def _focus_entry(self, target: Entry) -> None:
        for iid, entry in self._tree_items.items():
            if entry is target:
                self.tree.selection_set(iid)
                self.tree.see(iid)
                self._render_details(entry)
                return

    # ------------------------------------------------------------------
    def export_txt(self) -> None:
        if not self.filtered_entries:
            messagebox.showinfo("No data", "There are no entries to export.")
            return
        path = filedialog.asksaveasfilename(
            title="Export to TXT",
            defaultextension=".txt",
            filetypes=[("Text", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return
        content = self._build_txt(self.filtered_entries)
        Path(path).write_text(content, encoding="utf-8")
        messagebox.showinfo("Export complete", f"Saved {len(self.filtered_entries)} entries to {path}.")

    # ------------------------------------------------------------------
    def export_rtf(self) -> None:
        if not self.filtered_entries:
            messagebox.showinfo("No data", "There are no entries to export.")
            return
        path = filedialog.asksaveasfilename(
            title="Export to RTF",
            defaultextension=".rtf",
            filetypes=[("Rich Text", "*.rtf"), ("All files", "*.*")],
        )
        if not path:
            return
        content = self._build_rtf(self.filtered_entries)
        Path(path).write_text(content, encoding="utf-8")
        messagebox.showinfo("Export complete", f"Saved {len(self.filtered_entries)} entries to {path}.")

    # ------------------------------------------------------------------
    @staticmethod
    def _format_entry_lines(entry: Entry) -> List[str]:
        lines = []
        head = entry.get("headword") or entry.get("dragon") or entry.get("id") or "?"
        lines.append(f"Headword: {head}")
        lines.append(f"Type: {entry.get('type', '')}")
        lines.append(f"Dragon: {entry.get('dragon', '')}")
        lines.append(f"Middle Dragon: {entry.get('dragon_middle', '')}")
        lines.append(f"Low Dragon: {entry.get('dragon_low', '')}")
        lines.append(f"English: {entry.get('english_gloss', entry.get('english', ''))}")
        roots_text = ", ".join(LexiconViewer._morpheme_list(entry))
        lines.append(f"Roots: {roots_text or '(none)'}")
        lines.append(f"IPA: {entry.get('ipa', '')}")
        tags = ", ".join(entry.get("tags", []))
        lines.append(f"Tags: {tags}")
        lines.append(f"Notes: {entry.get('notes', '')}")
        lines.append(f"Created: {entry.get('created_at', '')}")
        examples = entry.get("examples", []) or []
        if examples:
            lines.append("Examples:")
            for ex in examples:
                if isinstance(ex, dict):
                    dragon = ex.get("dragon", "")
                    english = ex.get("english", "")
                    lines.append(f"  - {dragon} = {english}" if english else f"  - {dragon}")
                else:
                    lines.append(f"  - {ex}")
        return lines

    # ------------------------------------------------------------------
    def _build_txt(self, entries: List[Entry]) -> str:
        blocks: List[str] = []
        for entry in entries:
            blocks.append("\n".join(self._format_entry_lines(entry)))
        return "\n\n".join(blocks)

    # ------------------------------------------------------------------
    def _build_rtf(self, entries: List[Entry]) -> str:
        lines = ["{\\rtf1\\ansi\\deff0", "\\b Dragon Lexicon Export\\b0\\par"]
        for entry in entries:
            lines.append("\\par")
            head = entry.get("headword") or entry.get("dragon") or entry.get("id") or "?"
            entry_lines = self._format_entry_lines(entry)
            lines.append(f"\\b {self._rtf_escape(head)}\\b0\\par")
            for text_line in entry_lines[1:]:
                lines.append(self._rtf_escape(text_line) + "\\par")
        lines.append("}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    @staticmethod
    def _rtf_escape(text: str) -> str:
        escaped = []
        for char in text:
            code = ord(char)
            if char in {"\\", "{", "}"}:
                escaped.append("\\" + char)
            elif 0 <= code <= 127:
                escaped.append(char)
            else:
                escaped.append(f"\\u{code}?")
        return "".join(escaped)


def main() -> None:
    root = tk.Tk()
    LexiconViewer(root)
    root.mainloop()


if __name__ == "__main__":
    main()
