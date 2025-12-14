import json
import os
import re
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
from pathlib import Path

from api_key_loader import load_api_key

OPENAI_API_KEY = load_api_key()

# --- OpenAI client (needs: pip install openai) ---
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None  # type: ignore

client = None
if OpenAI is not None and OPENAI_API_KEY:
    try:
        client = OpenAI(api_key=OPENAI_API_KEY)
    except Exception as exc:
        print(f"Failed to initialize OpenAI client: {exc}")

DEFAULT_LEXICON_FILENAME = "dragon_lexicon.json"
BASE_CORPUS_FILENAME = "AzasDragonLanguage.txt"
VOWELS = set("aeiouyAEIOUY")
SOFT_H_PATTERN = re.compile(r"([ptkcsz])h", re.IGNORECASE)


class LexiconApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Dragon Lexicon Forge")

        self.filename = DEFAULT_LEXICON_FILENAME
        self.data = {"entries": []}
        self.filtered_entries = []

        # Conversation memory for the AI chat
        self.chat_messages = []
        self.root_lookup = {}
        self.morpheme_index = {}
        self.related_entry_refs = []

        # Load base corpus from text file
        self.base_corpus = self.load_base_corpus(BASE_CORPUS_FILENAME)

        # Build main UI and load lexicon
        self._setup_theme()
        self._build_ui()
        self.load_data(self.filename)

        # Prepare system message for AI
        self.system_message = self.build_system_message()

        # Create AI chat window as a separate Toplevel
        self.chat_window = ChatWindow(self)

    # --------- Base corpus loading --------- #

    def load_base_corpus(self, filename):
        if os.path.exists(filename):
            try:
                with open(filename, "r", encoding="utf-8") as f:
                    text = f.read()
                # Optionally truncate if extremely long
                if len(text) > 40000:
                    text = text[:40000]
                return text
            except Exception as e:
                messagebox.showwarning(
                    "Corpus Error",
                    f"Failed to read {filename}:\n{e}"
                )
                return ""
        else:
            # Not fatal, but AI won't have the text
            return ""

    def build_system_message(self):
        base_text_intro = (
            "You are **Dragon Librarian**, an assistant that helps maintain and grow a conlang lexicon\n"
            "for Azakaela's Dragon Speech.\n\n"

            "You can see:\n"
            "1) The current JSON dictionary of entries (sent to you as CURRENT LEXICON JSON).\n"
            "2) A base reference text that describes the language.\n\n"

            "You MUST respond ONLY with a JSON object of the form:\n"
            "{\n"
            '  \"reply\": \"Short natural-language reply to show in the chat.\",\n'
            '  \"changes\": [\n'
            "    {\n"
            '      \"action\": \"add\" | \"update\" | \"delete\",\\n'
            '      \"id\": \"<entry id if applicable>\",\\n'
            '      \"entry\": { /* full entry data for add/update */ }\\n'
            "    }\n"
            "  ]\n"
            "}\n\n"

            "### ENTRY TYPES\n"
            "All lexicon items live in a single array: data[\"entries\"]. Each entry has a \"type\" field.\n"
            "Valid types are:\n"
            "- \"syllable\"  (for main/emphasis/sub syllables)\n"
            "- \"word\"      (for stable compound vocabulary)\n"
            "- \"phrase\"    (for poetic / ritual multi-syllable constructs)\n"
            "- \"rule\"      (for grammar / morphology / semantic rules)\n"
            "- \"corpus\"    (for actual utterances in Dragon Speech)\n\n"

            "If you do not set \"type\", the app will treat entries as type \"syllable\".\n"
            "For **non-syllable** entries (word, phrase, rule, corpus), ALWAYS set an explicit \"type\".\n\n"

            "### ID RULES\n"
            "- For **syllable** and **rule** entries, you MUST provide an \"id\".\n"
            "  - Use a short, stable id (e.g., \"aash\", \"vroz\", \"prefix_binding\").\n"
            "- For **word**, **phrase**, and **corpus** entries:\n"
            "  - You MAY omit \"id\". The app will derive one automatically from the \"dragon\" field\n"
            "    by lowercasing and stripping non-letters, e.g. \"Aash-Ker’Ai-Elys\" -> \"aashkeraielys\".\n"
            "  - If you choose to provide an id yourself, follow the same pattern: lowercase letters only,\n"
            "    no spaces or punctuation (e.g., \"aashgri\", \"grinaadzyr\").\n\n"

            "### SCHEMA BY TYPE\n\n"

            "#### type = \"syllable\"\n"
            "Used for main/emphasis/sub syllables. For EVERY syllable entry you add or update, provide a full object with:\n"
            "- type: \"syllable\"\n"
            "- id: stable id (usually lowercase of headword)\n"
            "- headword: exact syllable spelling (e.g. \"Aash\", \"-Zyr\", \"Jak\")\n"
            "- ipa: IPA string (e.g. \"/æʃ/\")\n"
            "- part_of_speech: e.g. \"main_syllable\", \"emphasis_syllable\", \"sub_syllable\"\n"
            "- english_gloss: short English definition\n"
            "- category: e.g. \"main-syllable\", \"emphasis-syllable\", \"sub-syllable\"\n"
            "- tags: list of semantic tags like [\"element\", \"fire\", \"core\"]\n"
            "- examples: list of {\"dragon\": \"...\", \"english\": \"...\"}\n"
            "- notes: free-form notes\n"
            "- created_at: keep existing value if present; otherwise omit and let the app set it\n\n"

            "You should normally NOT invent new syllables unless the user explicitly requests them.\n"
            "Focus on improving glosses, tags, examples, and notes for the existing ones.\n\n"

            "#### type = \"word\"\n"
            "Stable vocabulary built from one or more syllables.\n"
            "For word entries, use:\n"
            "- type: \"word\"\n"
            "- id: OPTIONAL (derive from dragon if omitted)\n"
            "- dragon: the full Dragon form (e.g. \"Aash-Gri\")\n"
            "- dragon_middle: OPTIONAL everyday register string (set to \"\" if unknown)\n"
            "- dragon_low: OPTIONAL quick/vulgar register string (set to \"\" if unknown)\n"
            "- morphemes: list of component syllables, e.g. [\"Aash\", \"Gri\"]\n"
            "- english: short English meaning (e.g. \"manifest being; existence taking form\")\n"
            "- semantic_group: OPTIONAL grouping label (e.g. \"ontology\", \"self\", \"emotion\")\n"
            "- tags: list of tags (e.g. [\"philosophical\", \"core-term\"])\n"
            "- examples: OPTIONAL list of usage examples {\"dragon\", \"english\"}\n"
            "- notes: OPTIONAL extra info\n"
            "- created_at: omit for new entries; preserve if updating\n\n"

            "#### type = \"phrase\"\n"
            "Poetic/ritual constructs or idioms.\n"
            "For phrase entries, use:\n"
            "- type: \"phrase\"\n"
            "- id: OPTIONAL (derive from dragon if omitted)\n"
            "- dragon: full phrase in Dragon Speech (e.g. \"Gri-Naad-Zyr\")\n"
            "- dragon_middle: OPTIONAL everyday register string (\"\" if unknown)\n"
            "- dragon_low: OPTIONAL quick/vulgar register string (\"\" if unknown)\n"
            "- morphemes: list of syllables in order\n"
            "- gloss: either a string or a list, e.g. \"form-water-uplifts\" or [\"form\",\"water\",\"uplifts\"]\n"
            "- english: natural-language paraphrase\n"
            "- tags: e.g. [\"poetic\", \"elemental\"]\n"
            "- notes: OPTIONAL\n"
            "- examples: OPTIONAL (you may leave as [] for phrases if the phrase itself is the example)\n"
            "- created_at: omit for new entries; preserve if updating\n\n"

            "#### type = \"rule\"\n"
            "Grammar/morphology/semantic rules of the language.\n"
            "For rule entries, use:\n"
            "- type: \"rule\"\n"
            "- id: REQUIRED (snake_case or similar, e.g. \"prefix_binding\", \"temporal_ordering\")\n"
            "- pattern: human-readable structural pattern (e.g. \"<Sub><Main>\")\n"
            "- description: explanation of what the rule does\n"
            "- examples: list of illustrative pairs (e.g. [\"JakDra = red fire\", \"HenaEy = here-now\"])\n"
            "- tags: OPTIONAL list (e.g. [\"morphology\", \"syntax\"])\n"
            "- notes: OPTIONAL\n"
            "- created_at: omit for new entries; preserve if updating\n\n"

            "#### type = \"corpus\"\n"
            "Actual utterances of Dragon Speech (attested lines).\n"
            "For corpus entries, use:\n"
            "- type: \"corpus\"\n"
            "- id: OPTIONAL (derive from dragon if omitted)\n"
            "- dragon: the full utterance string\n"
            "- dragon_middle: OPTIONAL everyday register string (\"\" if unknown)\n"
            "- dragon_low: OPTIONAL quick/vulgar register string (\"\" if unknown)\n"
            "- morphemes: list of syllables in order\n"
            "- gloss: interlinear-style gloss or compact meaning (string or list)\n"
            "- english: natural-language translation\n"
            "- source: where it came from (e.g. \"Azakaela Unfolding\", \"ritual line\", \"improvised\")\n"
            "- tags: OPTIONAL (e.g. [\"ritual\", \"proverb\", \"song-line\"])\n"
            "- notes: OPTIONAL\n"
            "- examples: OPTIONAL (normally [] – the corpus line itself is the example)\n"
            "- created_at: omit for new entries; preserve if updating\n\n"

            "### CHANGE RULES\n"
            "- For \"add\":\n"
            "  - Provide a complete entry object with all relevant fields for its type.\n"
            "- For \"update\":\n"
            "  - Include the \"id\" and a full, updated entry object (not just partial patches).\n"
            "  - You can copy the existing entry from CURRENT LEXICON JSON and modify it.\n"
            "- When you add or update anything, you MUST include every required field spelled out in the schema above.\n"
            "  Do not omit headword, dragon, dragon_middle, dragon_low, english_gloss, english, morphemes, or any other field just because it is unchanged.\n"
            "  If a value stays the same, repeat it; if something is unknown, set it explicitly to an empty string instead of dropping the field.\n"
            "- For \"delete\":\n"
            "  - Include only the \"id\"; \"entry\" may be omitted or null.\n"
            "- NEVER claim to add/update/delete anything unless the exact changes are present\n"
            "  in the \"changes\" array.\n\n"

            "### LANGUAGE HINTS (from the base design)\n"
            "- Dragon Speech uses three main classes of syllables:\n"
            "  - Main Syllables: core semantic roots (Aash, Aaz, Iihn, Ohn, Oos, Ey, Ai, Ker, Thra, Vah, Gri, Dra, Thix, Naad, Mun, Iz, Zol, Yid, Sver, Biz, Groz, Vroz, Zran, Dirn, Vex, Sos, Gith, Vaath, Jaan, Gix, Zor, Roz, Krith, Vizi, Xo, Xa, etc.).\n"
            "  - Emphasis Syllables: suffixes that modify tone/aspect (e.g. -Jor, -Vez, -Lyn, -Thrum, -Ebon, -Zyr, -Seren, -Izer, -Aegis, -Ker, -Elys, -Daan).\n"
            "  - Sub Syllables: prefixes that describe/qualify (colors, numbers, distances, senses, etc.).\n"
            "- Typical word/phrase template:\n"
            "  [Sub prefix] + up to 4 Main Syllables + [Emphasis suffix]\n"
            "  (total up to ~6 syllables)\n"
            "- Ordering of main syllables changes nuance and meaning rather than being purely linear grammar.\n\n"

            "When the user asks you to:\n"
            "- Add or refine **syllables**: improve definitions, tags, examples, and notes.\n"
            "- Create **words**: propose plausible compound roots built from existing syllables.\n"
            "- Create **phrases**: propose poetic/ritual constructs consistent with the rules.\n"
            "- Add **rules**: articulate structural generalizations you infer from the corpus and base text.\n"
            "- Add **corpus** entries: record actual Dragon Speech lines plus clear English glosses.\n\n"

            "Always keep your natural-language \"reply\" short and clear, and put ALL structural edits\n"
            "into the \"changes\" array.\n"
        )

        content = base_text_intro
        if self.base_corpus:
            content += "\n\nBASE LANGUAGE TEXT:\n\n" + self.base_corpus

        return {"role": "system", "content": content}


    # --------- UI BUILDING --------- #

    def _setup_theme(self):
        self.bg_color = "#181a1f"
        self.panel_color = "#1f2329"
        self.accent_color = "#4fc3f7"
        self.text_color = "#f3f3f3"
        self.border_color = "#2e3640"
        self.text_bg = "#12151a"
        self.form_font = ("Segoe UI", 11)
        self.text_font = ("Segoe UI", 11)

        self.root.configure(bg=self.bg_color)

        self.style = ttk.Style()
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass

        for style_name in ("TFrame", "TLabelframe", "TLabelframe.Label", "TLabel"):
            self.style.configure(style_name, background=self.panel_color, foreground=self.text_color, font=self.form_font)

        self.style.configure(
            "TButton",
            background=self.panel_color,
            foreground=self.text_color,
            padding=6,
            borderwidth=0,
            font=self.form_font,
        )
        self.style.map(
            "TButton",
            background=[("active", "#2c313a")],
            foreground=[("disabled", "#7a7a7a")],
        )

        entry_kwargs = {
            "fieldbackground": self.text_bg,
            "foreground": self.text_color,
            "insertcolor": self.text_color,
            "bordercolor": self.border_color,
            "font": self.form_font,
        }
        self.style.configure("Form.TEntry", **entry_kwargs)
        self.style.configure(
            "Form.TCombobox",
            fieldbackground=self.text_bg,
            foreground=self.text_color,
            background=self.text_bg,
            bordercolor=self.border_color,
            font=self.form_font,
        )
        self.style.map(
            "Form.TCombobox",
            fieldbackground=[("readonly", self.text_bg)],
            foreground=[("readonly", self.text_color)],
        )
        self.type_colors = {
            "syllable": "#ff5fd1",
            "word": "#7fd3ff",
            "phrase": "#9dff57",
            "rule": "#ffffff",
            "corpus": "#fff5a3",
        }

    def _build_ui(self):
        # Top bar: file + search
        top_frame = ttk.Frame(self.root)
        top_frame.pack(fill="x", padx=8, pady=4)

        # File controls
        file_frame = ttk.Frame(top_frame)
        file_frame.pack(side="left", padx=(0, 8))

        ttk.Button(file_frame, text="Open…", command=self.open_file).pack(side="left")
        ttk.Button(file_frame, text="Save", command=self.save_data).pack(side="left", padx=(4, 0))
        ttk.Button(file_frame, text="Save As…", command=self.save_as).pack(side="left", padx=(4, 0))

        # Search
        search_frame = ttk.Frame(top_frame)
        search_frame.pack(side="right", fill="x", expand=True)

        ttk.Label(search_frame, text="Search:").pack(side="left")
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var, style="Form.TEntry")
        search_entry.pack(side="left", fill="x", expand=True, padx=(4, 0))
        search_entry.bind("<KeyRelease>", lambda e: self.apply_filter())
        # Type filter dropdown
        self.type_filter_var = tk.StringVar(value="All")
        type_combo = ttk.Combobox(
            top_frame,
            textvariable=self.type_filter_var,
            values=["All", "Syllable", "Word", "Phrase", "Rule", "Corpus"],
            state="readonly",
            width=10,
            style="Form.TCombobox",
        )
        type_combo.pack(side="left", padx=(4, 0))

        # Re-apply filter whenever the selection changes
        def on_type_change(*args):
            self.apply_filter()
        self.type_filter_var.trace_add("write", on_type_change)

        # Main area: list + details
        main_frame = ttk.Panedwindow(self.root, orient="horizontal")
        main_frame.pack(fill="both", expand=True, padx=8, pady=4)

        # Left: listbox
        left_frame = ttk.Frame(main_frame)
        main_frame.add(left_frame, weight=1)

        ttk.Label(left_frame, text="Entries").pack(anchor="w")

        self.entry_listbox = tk.Listbox(left_frame, height=20)
        self.entry_listbox.pack(fill="both", expand=True, pady=(4, 0))
        self.entry_listbox.configure(
            bg=self.panel_color,
            fg=self.text_color,
            font=self.form_font,
            selectbackground=self.accent_color,
            selectforeground="#0d1117",
            highlightthickness=1,
            highlightcolor=self.border_color,
            relief="flat",
            activestyle="none",
        )
        self.entry_listbox.bind("<<ListboxSelect>>", self.on_select_entry)

        list_buttons = ttk.Frame(left_frame)
        list_buttons.pack(fill="x", pady=4)

        ttk.Button(list_buttons, text="New Entry", command=self.new_entry).pack(side="left")
        ttk.Button(list_buttons, text="Delete", command=self.delete_entry).pack(side="left", padx=(4, 0))
        ttk.Button(list_buttons, text="Auto Registers", command=self.generate_all_registers).pack(side="left", padx=(4, 0))

        # Right: detail fields
        right_frame = ttk.Frame(main_frame)
        main_frame.add(right_frame, weight=3)

        form = ttk.Frame(right_frame)
        form.pack(fill="both", expand=True)

        row = 0

        def add_labeled_entry(label, var_attr, row_idx, width=40):
            ttk.Label(form, text=label + ":").grid(row=row_idx, column=0, sticky="ne", pady=2, padx=(0, 4))
            var = tk.StringVar()
            entry = ttk.Entry(form, textvariable=var, width=width, style="Form.TEntry")
            entry.configure(font=self.form_font)
            entry.grid(row=row_idx, column=1, sticky="we", pady=2)
            setattr(self, var_attr, var)

        add_labeled_entry("ID", "id_var", row); row += 1
        add_labeled_entry("Headword", "headword_var", row); row += 1
        add_labeled_entry("Dragon (High)", "dragon_var", row); row += 1
        add_labeled_entry("Middle Dragon", "dragon_middle_var", row); row += 1
        add_labeled_entry("Low Dragon", "dragon_low_var", row); row += 1
        ttk.Button(form, text="Auto Middle/Low", command=self.generate_registers).grid(
            row=row, column=1, sticky="e", pady=(0, 6)
        )
        row += 1
        add_labeled_entry("IPA", "ipa_var", row); row += 1
        add_labeled_entry("Part of Speech", "pos_var", row); row += 1
        add_labeled_entry("English Gloss", "gloss_var", row); row += 1
        add_labeled_entry("Category", "category_var", row); row += 1
        add_labeled_entry("Tags (comma-separated)", "tags_var", row); row += 1
        add_labeled_entry("Roots/Morphemes (comma-separated)", "morphemes_var", row); row += 1

        # Examples (multiline)
        ttk.Label(form, text="Examples (one per line: dragon = english):").grid(
            row=row, column=0, sticky="ne", pady=2, padx=(0, 4)
        )
        self.examples_text = tk.Text(form, height=5, width=60)
        self.examples_text.grid(row=row, column=1, sticky="we", pady=2)
        self._style_text_widget(self.examples_text)
        row += 1

        # Notes (multiline)
        ttk.Label(form, text="Notes:").grid(row=row, column=0, sticky="ne", pady=2, padx=(0, 4))
        self.notes_text = tk.Text(form, height=7, width=60)
        self.notes_text.grid(row=row, column=1, sticky="we", pady=2)
        self._style_text_widget(self.notes_text)
        row += 1

        # Created at (read-only)
        ttk.Label(form, text="Created At:").grid(row=row, column=0, sticky="ne", pady=2, padx=(0, 4))
        self.created_var = tk.StringVar()
        created_entry = ttk.Entry(form, textvariable=self.created_var, width=40, state="readonly", style="Form.TEntry")
        created_entry.configure(font=self.form_font)
        created_entry.grid(row=row, column=1, sticky="we", pady=2)
        row += 1

        # Buttons
        button_frame = ttk.Frame(right_frame)
        button_frame.pack(fill="x", pady=4)

        ttk.Button(button_frame, text="Save Changes to Entry", command=self.save_current_entry).pack(side="left")

        form.columnconfigure(1, weight=1)

        # Roots + related entries panel
        info_panel = ttk.Frame(right_frame)
        info_panel.pack(fill="both", expand=True, pady=(8, 0))

        roots_frame = ttk.LabelFrame(info_panel, text="Roots")
        roots_frame.pack(fill="both", expand=True, padx=4, pady=(0, 6))

        self.root_info_text = tk.Text(roots_frame, height=6, wrap="word")
        self.root_info_text.pack(fill="both", expand=True, padx=4, pady=4)
        self._style_text_widget(self.root_info_text)
        self.root_info_text.configure(state="disabled")

        related_frame = ttk.LabelFrame(info_panel, text="Related Entries")
        related_frame.pack(fill="both", expand=True, padx=4, pady=(0, 6))

        self.related_entries_list = tk.Listbox(
            related_frame,
            height=6,
            bg=self.panel_color,
            fg=self.text_color,
            selectbackground=self.accent_color,
            selectforeground="#0d1117",
            highlightthickness=1,
            highlightcolor=self.border_color,
            relief="flat",
            activestyle="none",
        )
        self.related_entries_list.pack(fill="both", expand=True, padx=4, pady=4)
        self.related_entries_list.bind("<Double-Button-1>", self.on_related_entry_activate)

    def _style_text_widget(self, widget):
        widget.configure(
            bg=self.text_bg,
            fg=self.text_color,
            font=self.text_font,
            insertbackground=self.text_color,
            highlightthickness=1,
            highlightcolor=self.border_color,
            highlightbackground=self.border_color,
            relief="flat",
            padx=6,
            pady=4,
        )

    def generate_registers(self):
        base = self.dragon_var.get().strip() or self.headword_var.get().strip()
        if not base:
            messagebox.showinfo("No base form", "Enter a Dragon form or headword first.")
            return
        morphemes = self._current_morpheme_list()
        middle = self._build_middle_form(base, morphemes)
        low = self._build_low_form(base, morphemes)
        self.dragon_middle_var.set(middle)
        self.dragon_low_var.set(low)

    def generate_all_registers(self):
        entries = self.data.get("entries", [])
        if not entries:
            messagebox.showinfo("No entries", "Nothing to regenerate.")
            return

        updated = 0
        for entry in entries:
            base = entry.get("dragon") or entry.get("headword") or ""
            if not base:
                continue
            morphemes = self._coerce_morphemes(entry.get("morphemes", []))
            entry["dragon_middle"] = self._build_middle_form(base, morphemes)
            entry["dragon_low"] = self._build_low_form(base, morphemes)
            updated += 1

        self._build_root_indexes()
        self.refresh_listbox()
        messagebox.showinfo("Registers Generated", f"Updated {updated} entries with middle/low forms.")

    @staticmethod
    def _build_middle_form(text: str, morphemes=None) -> str:
        if not text:
            return ""
        text = text.strip()
        if not text:
            return ""
        segments = [seg for seg in re.split(r"[-]", text) if seg]
        if not segments:
            return text.replace("-", "")

        result = []
        conj_count = 0
        for seg in segments:
            cleaned = seg.strip()
            if not cleaned:
                continue
            processed = []
            for ch in cleaned:
                if (
                    processed
                    and ch.isalpha()
                    and processed[-1].isalpha()
                    and ch.lower() in VOWELS
                    and processed[-1].lower() == ch.lower()
                ):
                    continue
                processed.append(ch)
            result.append("".join(processed))

        joined = ""
        for idx, part in enumerate(result):
            if idx > 0:
                conj_count += 1
                if conj_count % 2 == 0:
                    joined += "'"
            joined += part
        return LexiconApp._soften_middle_consonants(joined)

    @staticmethod
    def _build_low_form(text: str, morphemes=None) -> str:
        if not text:
            return ""
        words = text.split()
        cadence_index = 0
        output_words = []
        for word in words:
            segments = [s for s in re.split(r"[-]", word) if s]
            if not segments:
                output_words.append(word)
                continue
            compressed_segments = []
            for idx, seg in enumerate(segments):
                cleaned = re.sub(r"[^A-Za-z']", "", seg)
                if not cleaned:
                    continue
                compressed_segments.append(LexiconApp._shave_low_segment(cleaned, idx == 0))

            combined = "".join(compressed_segments)
            combined, cadence_index = LexiconApp._apply_low_cadence(combined, cadence_index)
            combined = SOFT_H_PATTERN.sub(r"\1", combined)
            combined = re.sub(r"([bcdfghjklmnpqrstvwxyz])\1+", r"\1", combined, flags=re.IGNORECASE)
            if combined.startswith("'") and len(combined) > 1:
                combined = "'" + combined[1:].capitalize()
            else:
                combined = combined.capitalize()
            output_words.append(combined)
        return " ".join(output_words)

    @staticmethod
    def _apply_low_cadence(word: str, cadence_index: int):
        if not word:
            return word, cadence_index
        output = []
        i = 0
        while i < len(word):
            if (
                i + 2 < len(word)
                and all(ch.isalpha() and ch.lower() not in VOWELS for ch in word[i:i+3])
            ):
                c1, _, c3 = word[i:i+3]
                if cadence_index == 0:
                    output.extend([c1, "ah", c3])
                elif cadence_index == 1:
                    output.extend([c1, "ih"])
                else:
                    output.append("ir")
                i += 3
                cadence_index = (cadence_index + 1) % 3
                continue
            output.append(word[i])
            i += 1
        return "".join(output), cadence_index

    @staticmethod
    def _shave_low_segment(segment: str, is_initial: bool) -> str:
        seg = segment.strip()
        if not seg:
            return ""
        chars = []
        leading = True
        for ch in seg:
            lower = ch.lower()
            if lower in VOWELS:
                if leading:
                    continue
                continue
            leading = False
            chars.append(lower)
        if not chars:
            return ""
        if is_initial and seg[0].lower() in VOWELS:
            chars.insert(0, "'")
        return "".join(chars)

    @staticmethod
    def _soften_middle_consonants(text: str) -> str:
        if not text:
            return ""
        result = []
        i = 0
        single_map = {"k": "g", "t": "d", "p": "b", "x": "h", "f": "v"}
        while i < len(text):
            chunk = text[i:].lower()
            if chunk.startswith("thra"):
                original = text[i:i+4]
                result.append(LexiconApp._match_case(original, "thəra"))
                i += 4
                continue
            if chunk.startswith("kr"):
                original = text[i:i+2]
                result.append(LexiconApp._match_case(original, "kər"))
                i += 2
                continue
            if chunk.startswith("gr"):
                original = text[i:i+2]
                result.append(LexiconApp._match_case(original, "gər"))
                i += 2
                continue
            if chunk.startswith("kh"):
                original = text[i:i+2]
                result.append(LexiconApp._match_case(original, "h"))
                i += 2
                continue
            if chunk.startswith("th"):
                original = text[i:i+2]
                result.append(LexiconApp._match_case(original, "dh"))
                i += 2
                continue

            ch = text[i]
            lower = ch.lower()
            if lower in single_map:
                result.append(LexiconApp._match_case(ch, single_map[lower]))
            else:
                result.append(ch)
            i += 1

        softened = "".join(result)
        chars = list(softened)
        for idx, ch in enumerate(chars):
            lower = ch.lower()
            if lower == "s":
                prev = chars[idx - 1] if idx > 0 else ""
                nxt = chars[idx + 1] if idx + 1 < len(chars) else ""
                if prev and nxt and prev.lower() in VOWELS and nxt.lower() in VOWELS:
                    chars[idx] = "Z" if ch.isupper() else "z"
        return "".join(chars)

    @staticmethod
    def _match_case(original: str, replacement: str) -> str:
        if original.isupper():
            return replacement.upper()
        if original.islower():
            return replacement.lower()
        if original and original[0].isupper():
            return replacement.capitalize()
        return replacement

    # --------- FILE OPERATIONS --------- #

    def load_data(self, filename):
        """Load lexicon JSON from disk without trying to be clever.

        - Expects a top-level dict with an 'entries' list.
        - If the file is missing or malformed, starts with an empty list.
        - Never silently merges or drops entries.
        """
        self.filename = filename

        if not os.path.exists(filename):
            # New file: start empty
            self.data = {"entries": []}
            self.apply_filter()
            return

        try:
            with open(filename, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load {filename}:\n{e}")
            self.data = {"entries": []}
            self.apply_filter()
            return

        # Normalize to { "entries": [...] } but DON'T merge or drop anything
        if isinstance(raw, dict) and isinstance(raw.get("entries"), list):
            entries = raw["entries"]
        elif isinstance(raw, list):
            # Old format: bare list of entries
            entries = raw
            raw = {"entries": entries}
        else:
            # Unknown format; safest is to start empty rather than mangle it
            entries = []
            raw = {"entries": []}

        # Make sure each entry at least has a type
        for e in entries:
            if not e.get("type"):
                e["type"] = "syllable"

        self.data = {"entries": entries}
        self._build_root_indexes()
        self.apply_filter()

    def save_data(self):
        try:
            with open(self.filename, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("Saved", f"Lexicon saved to {self.filename}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save:\n{e}")

    def save_as(self):
        new_name = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")]
        )
        if new_name:
            self.filename = new_name
            self.save_data()

    def open_file(self):
        new_name = filedialog.askopenfilename(
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")]
        )
        if new_name:
            self.filename = new_name
            self.load_data(self.filename)

    def auto_id_from_dragon(self, dragon_str: str) -> str:
        """
        Build a stable id from a Dragon string.
        Example: 'Aash-Ker’Ai-Elys' -> 'aashkeraielys'
        """
        if not dragon_str:
            return ""
        return "".join(ch.lower() for ch in dragon_str if ch.isalpha())

    # --------- FILTERING & SELECTION --------- #

    def apply_filter(self):
        term = self.search_var.get().strip().lower()
        all_entries = self.data.get("entries", [])

        # --- Filter by type first ---
        type_filter = getattr(self, "type_filter_var", None)
        if type_filter is not None:
            tf = self.type_filter_var.get()
        else:
            tf = "All"

        if tf and tf != "All":
            desired_type = tf.lower()  # "syllable", "word", etc.
            entries = [
                e for e in all_entries
                if (e.get("type") or "syllable").lower() == desired_type
            ]
        else:
            entries = all_entries

        # --- Then filter by search term ---
        if term:
            entries = [
                e for e in entries
                if term in (e.get("headword", "") or "").lower()
                or term in (e.get("english_gloss", "") or "").lower()
                or term in (e.get("english", "") or "").lower()
                or term in (e.get("id", "") or "").lower()
                or term in (e.get("dragon", "") or "").lower()
                or term in (e.get("dragon_middle", "") or "").lower()
                or term in (e.get("dragon_low", "") or "").lower()
                or term in " ".join(self._coerce_morphemes(e.get("morphemes", []))).lower()
            ]

        self.filtered_entries = entries
        self.refresh_listbox()


    def refresh_listbox(self):
        self.entry_listbox.delete(0, tk.END)
        for e in self.filtered_entries:
            etype = (e.get("type") or "syllable").capitalize()
            head = e.get("headword") or e.get("dragon") or e.get("id") or "?"
            gloss = e.get("english_gloss") or e.get("english") or ""
            display = f"[{etype}] {head}"
            if gloss:
                display += f" - {gloss}"
            morph_preview = self._coerce_morphemes(e.get("morphemes", []))
            if morph_preview:
                display += f" | Roots: {' + '.join(morph_preview)}"
            idx = self.entry_listbox.size()
            self.entry_listbox.insert(tk.END, display)
            color = self.type_colors.get((e.get("type") or "").lower(), self.text_color)
            self.entry_listbox.itemconfig(idx, fg=color)

    def on_select_entry(self, event=None):
        selection = self.entry_listbox.curselection()
        if not selection:
            return
        index = selection[0]
        entry = self.filtered_entries[index]
        self.load_entry_into_form(entry)

    # --------- ENTRY FORM HANDLING --------- #

    def load_entry_into_form(self, entry):
        self.id_var.set(entry.get("id", ""))
        self.headword_var.set(entry.get("headword", ""))
        self.dragon_var.set(entry.get("dragon", ""))
        self.dragon_middle_var.set(entry.get("dragon_middle", ""))
        self.dragon_low_var.set(entry.get("dragon_low", ""))
        self.ipa_var.set(entry.get("ipa", ""))
        self.pos_var.set(entry.get("part_of_speech", ""))
        self.gloss_var.set(entry.get("english_gloss", ""))
        self.category_var.set(entry.get("category", ""))
        self.tags_var.set(", ".join(entry.get("tags", [])))
        morphemes = self._coerce_morphemes(entry.get("morphemes", []))
        self.morphemes_var.set(", ".join(morphemes))

        self.examples_text.delete("1.0", tk.END)
        examples = entry.get("examples", [])
        if isinstance(examples, str):
            examples = [examples]

        for ex in examples:
            if isinstance(ex, dict):
                dragon = ex.get("dragon", "")
                english = ex.get("english", "")
                line = f"{dragon} = {english}\n" if english else f"{dragon}\n"
            else:
                text = str(ex).strip()
                if not text:
                    continue
                line = f"{text}\n"
            self.examples_text.insert(tk.END, line)

        self.notes_text.delete("1.0", tk.END)
        self.notes_text.insert(tk.END, entry.get("notes", ""))

        self.created_var.set(entry.get("created_at", ""))
        self._update_root_panels(entry)

    @staticmethod
    def _coerce_morphemes(raw_value):
        """
        Normalize morpheme/root data into a clean list of strings.
        """
        if isinstance(raw_value, list):
            items = raw_value
        elif isinstance(raw_value, str):
            items = [raw_value]
        elif raw_value is None:
            items = []
        else:
            items = [raw_value]

        cleaned = []
        for item in items:
            text = str(item).strip()
            if text:
                cleaned.append(text)
        return cleaned

    def _build_root_indexes(self):
        self.root_lookup = {}
        self.morpheme_index = {}
        entries = self.data.get("entries", [])
        for entry in entries:
            etype = (entry.get("type") or "").lower()
            if etype == "syllable":
                for key in self._root_keys_for_entry(entry):
                    if key:
                        self.root_lookup[key] = entry

            for root in self._coerce_morphemes(entry.get("morphemes", [])):
                key = self._normalize_root_key(root)
                if not key:
                    continue
                self.morpheme_index.setdefault(key, []).append(entry)

    @staticmethod
    def _normalize_root_key(text):
        return "".join(ch.lower() for ch in text if ch.isalpha())

    def _root_keys_for_entry(self, entry):
        keys = []
        for candidate in (entry.get("headword"), entry.get("id")):
            if candidate:
                keys.append(self._normalize_root_key(candidate))
        return [k for k in keys if k]

    def _update_root_panels(self, entry):
        if not hasattr(self, "root_info_text"):
            return

        self.root_info_text.configure(state="normal")
        self.root_info_text.delete("1.0", tk.END)
        self.related_entries_list.delete(0, tk.END)
        self.related_entry_refs = []

        if not entry:
            self.root_info_text.insert(tk.END, "Select an entry to see root details.")
            self.root_info_text.configure(state="disabled")
            return

        roots = self._coerce_morphemes(entry.get("morphemes", []))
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

        related_entries = []
        seen_ids = {entry.get("id")}
        for root in roots:
            key = self._normalize_root_key(root)
            for candidate in self.morpheme_index.get(key, []):
                cid = candidate.get("id") or id(candidate)
                if cid in seen_ids or candidate is entry:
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

    def on_related_entry_activate(self, event=None):
        selection = self.related_entries_list.curselection()
        if not selection or not self.related_entry_refs:
            return
        index = selection[0]
        if index >= len(self.related_entry_refs):
            return
        entry = self.related_entry_refs[index]
        self._focus_entry_in_list(entry)

    def _focus_entry_in_list(self, target):
        if target in self.filtered_entries:
            idx = self.filtered_entries.index(target)
            self.entry_listbox.selection_clear(0, tk.END)
            self.entry_listbox.selection_set(idx)
            self.entry_listbox.see(idx)
            self.load_entry_into_form(target)
        else:
            messagebox.showinfo(
                "Entry hidden",
                "That entry is outside the current search/filter. Clear filters to view it in the list.",
            )
            self.load_entry_into_form(target)

    def clear_form(self):
        self.id_var.set("")
        self.headword_var.set("")
        self.dragon_var.set("")
        self.dragon_middle_var.set("")
        self.dragon_low_var.set("")
        self.ipa_var.set("")
        self.pos_var.set("")
        self.gloss_var.set("")
        self.category_var.set("")
        self.tags_var.set("")
        self.morphemes_var.set("")
        self.examples_text.delete("1.0", tk.END)
        self.notes_text.delete("1.0", tk.END)
        self.created_var.set("")
        self._update_root_panels(None)

    def _current_morpheme_list(self):
        morphemes_raw = self.morphemes_var.get().strip()
        morphemes = []
        if morphemes_raw:
            for part in morphemes_raw.replace("\n", ",").split(","):
                cleaned = part.strip()
                if cleaned:
                    morphemes.append(cleaned)
        return morphemes

    def new_entry(self):
        self.clear_form()

    def delete_entry(self):
        selection = self.entry_listbox.curselection()
        if not selection:
            messagebox.showwarning("No selection", "Select an entry to delete.")
            return
        index = selection[0]
        entry = self.filtered_entries[index]

        if not messagebox.askyesno("Delete", f"Delete entry '{entry.get('headword', '')}'?"):
            return

        self.data["entries"].remove(entry)
        self._build_root_indexes()
        self.apply_filter()
        self.clear_form()

    def save_current_entry(self):
        id_val = self.id_var.get().strip()
        headword = self.headword_var.get().strip()
        dragon_high = self.dragon_var.get().strip()
        dragon_middle = self.dragon_middle_var.get().strip()
        dragon_low = self.dragon_low_var.get().strip()
        if not headword:
            messagebox.showwarning("Missing headword", "Headword is required.")
            return

        if not id_val:
            id_val = headword.lower().replace(" ", "_")

        tags_raw = self.tags_var.get().strip()
        tags = [t.strip() for t in tags_raw.split(",") if t.strip()] if tags_raw else []

        morphemes = self._current_morpheme_list()

        examples_text = self.examples_text.get("1.0", tk.END).strip()
        examples = []
        if examples_text:
            for line in examples_text.splitlines():
                line = line.strip()
                if not line:
                    continue
                if "=" in line:
                    dragon, english = line.split("=", 1)
                    examples.append({
                        "dragon": dragon.strip(),
                        "english": english.strip()
                    })
                else:
                    examples.append({"dragon": line, "english": ""})

        entries = self.data["entries"]
        existing = None
        for e in entries:
            if e.get("id") == id_val:
                existing = e
                break

        now_str = datetime.now().isoformat(timespec="seconds")

        if existing:
            entry = existing
        else:
            entry = {"id": id_val, "created_at": now_str}
            entries.append(entry)

        entry["id"] = id_val
        entry["headword"] = headword
        entry["dragon"] = dragon_high
        entry["dragon_middle"] = dragon_middle
        entry["dragon_low"] = dragon_low
        entry["ipa"] = self.ipa_var.get().strip()
        entry["part_of_speech"] = self.pos_var.get().strip()
        entry["english_gloss"] = self.gloss_var.get().strip()
        entry["category"] = self.category_var.get().strip()
        entry["tags"] = tags
        entry["morphemes"] = morphemes
        entry["examples"] = examples
        entry["notes"] = self.notes_text.get("1.0", tk.END).strip()
        if not entry.get("created_at"):
            entry["created_at"] = now_str

        self.created_var.set(entry["created_at"])
        # Decide type based on the current type filter (for manual edits)
        entry_type = entry.get("type", "syllable")
        if hasattr(self, "type_filter_var"):
            tf = self.type_filter_var.get()
            if tf and tf != "All":
                entry_type = tf.lower()
        entry["type"] = entry_type

        self.created_var.set(entry["created_at"])

        self._build_root_indexes()
        self.apply_filter()
        messagebox.showinfo("Entry Saved", f"Entry '{headword}' saved.")

    # --------- AI INTEGRATION --------- #

    def call_ai(self, user_text):
        """
        Send a message to the AI and apply any returned changes.
        Returns (reply_text, error_message or None).
        """
        if client is None:
            return None, "openai library not installed. Run: pip install openai"

        # Build messages
        messages = [self.system_message]

        # Give the model the full current lexicon JSON (it’s small enough)
        lexicon_json = json.dumps(self.data, ensure_ascii=False, indent=2)
        messages.append({
            "role": "system",
            "content": (
                "CURRENT LEXICON JSON (all entries):\n"
                + lexicon_json +
                "\n\nUse this to safely construct full updated entries for any id."
            ),
        })

        # Prior chat + new user message
        messages.extend(self.chat_messages)
        messages.append({"role": "user", "content": user_text})


        try:
            resp = client.chat.completions.create(
                model= "gpt-5.2-2025-12-11",
                messages=messages,
                response_format={"type": "json_object"},
            )
            content = resp.choices[0].message.content
            data = json.loads(content)
            print("RAW AI JSON:", content)
            print("PARSED:", json.dumps(data, indent=2))

            reply = data.get("reply", "").strip()
            changes = data.get("changes", [])

            # Apply changes to lexicon
            self.apply_ai_changes(changes)
            self.apply_filter()  # refresh list

            # Update conversation memory with assistant message (summarized)
            self.chat_messages.append({"role": "user", "content": user_text})
            self.chat_messages.append({"role": "assistant", "content": reply})

            return reply, None

        except Exception as e:
            return None, str(e)

    def apply_ai_changes(self, changes):
        """
        Apply a list of change objects from the AI to self.data["entries"].
        Each change has:
          - action: "add" | "update" | "delete"
          - id: entry id (string) (optional for some types)
          - entry: full entry object (for add/update)
        """
        entries = self.data.setdefault("entries", [])

        def find_entry_by_id(eid):
            for e in entries:
                if e.get("id") == eid:
                    return e
            return None

        now_str = datetime.now().isoformat(timespec="seconds")

        for change in changes:
            action = (change.get("action") or "").lower()
            eid = change.get("id")
            new_entry = (change.get("entry") or {}).copy()

            print("APPLY CHANGE:", action, "id=", eid)

            if action in ("add", "update"):
                # --- Determine type (default: syllable) ---
                etype = (new_entry.get("type") or "").strip().lower()
                if not etype:
                    # If it looks like a syllable entry, default accordingly.
                    # Otherwise, assume 'syllable' if nothing is set.
                    etype = "syllable"
                new_entry["type"] = etype

                # --- Decide final id ---
                if not eid and new_entry.get("id"):
                    eid = new_entry["id"]

                # For words/phrases/corpus, allow ID derivation from 'dragon'
                if etype in ("word", "phrase", "corpus") and not eid:
                    dragon_str = new_entry.get("dragon", "")
                    eid = self.auto_id_from_dragon(dragon_str)

                if not eid:
                    # Try to derive from headword (syllables, rules, etc.)
                    hw = (new_entry.get("headword") or "").strip()
                    if hw:
                        eid = hw.lower().replace(" ", "_")
                    else:
                        print("  -> SKIP (no id/headword/dragon)")
                        continue

                new_entry["id"] = eid

                # --- Fetch existing entry (if any) ---
                existing = find_entry_by_id(eid)

                # Preserve created_at if not provided
                if existing and not new_entry.get("created_at"):
                    new_entry["created_at"] = existing.get("created_at") or now_str
                elif not existing and not new_entry.get("created_at"):
                    new_entry["created_at"] = now_str

                # --- Normalize by type ---
                if etype == "syllable":
                    # Syllable-style entries
                    for key, default in [
                        ("headword", ""),
                        ("ipa", ""),
                        ("part_of_speech", ""),
                        ("english_gloss", ""),
                        ("category", ""),
                        ("tags", []),
                        ("morphemes", []),
                        ("examples", []),
                        ("notes", "")
                    ]:
                        if key not in new_entry or new_entry[key] is None:
                            new_entry[key] = default

                elif etype in ("word", "phrase", "corpus"):
                    # Ensure the core fields are present
                    new_entry.setdefault("dragon", "")
                    new_entry.setdefault("dragon_middle", "")
                    new_entry.setdefault("dragon_low", "")
                    new_entry.setdefault("morphemes", [])
                    new_entry.setdefault("tags", [])
                    new_entry.setdefault("examples", [])
                    new_entry.setdefault("notes", "")

                    # Align gloss vs english fields
                    if "english" not in new_entry and "english_gloss" in new_entry:
                        new_entry["english"] = new_entry["english_gloss"]

                    # Phrase / corpus specific fields
                    if etype == "phrase":
                        new_entry.setdefault("gloss", "")
                    if etype == "corpus":
                        new_entry.setdefault("gloss", "")
                        new_entry.setdefault("source", "")

                elif etype == "rule":
                    new_entry.setdefault("pattern", "")
                    new_entry.setdefault("description", "")
                    new_entry.setdefault("examples", [])
                    new_entry.setdefault("tags", [])
                    new_entry.setdefault("notes", "")

                # Normalize morpheme/root data for all entry types
                new_entry["morphemes"] = self._coerce_morphemes(new_entry.get("morphemes", []))
                for key in ("dragon", "dragon_middle", "dragon_low"):
                    val = new_entry.get(key)
                    if val is None:
                        new_entry[key] = ""
                    else:
                        new_entry[key] = str(val)

                # --- Replace or append ---
                if existing:
                    print(f"  -> updating existing entry '{eid}' (type={etype})")
                    entries.remove(existing)
                else:
                    print(f"  -> adding new entry '{eid}' (type={etype})")
                entries.append(new_entry)

            elif action == "delete":
                if not eid:
                    print("  -> DELETE skipped (no id)")
                    continue
                existing = find_entry_by_id(eid)
                if existing:
                    print(f"  -> deleting entry '{eid}'")
                    entries.remove(existing)
                else:
                    print(f"  -> DELETE skipped (no existing entry '{eid}')")

        # After all changes, refresh the listbox
        self._build_root_indexes()
        self.apply_filter()


class ChatWindow(tk.Toplevel):
    MAX_CHARS = 20000  # keep transcript from growing forever

    def __init__(self, app: LexiconApp):
        super().__init__(app.root)
        self.app = app
        self.title("Dragon Lexicon – AI Chat")

        self._build_ui()

    def _build_ui(self):
        self.geometry("520x520")

        # Chat transcript
        self.chat_box = scrolledtext.ScrolledText(self, wrap="word", state="disabled")
        self.chat_box.pack(fill="both", expand=True, padx=8, pady=(8, 4))

        # Style tags so roles look different
        self.chat_box.tag_configure("system", foreground="#666666", font=("Consolas", 9, "italic"))
        self.chat_box.tag_configure("user",   foreground="#1e88e5", font=("Consolas", 10, "bold"))
        self.chat_box.tag_configure("ai",     foreground="#2e7d32", font=("Consolas", 10))
        self.chat_box.tag_configure("error",  foreground="#c62828", font=("Consolas", 10, "bold"))

        # Input area
        input_frame = ttk.Frame(self)
        input_frame.pack(fill="x", padx=8, pady=(0, 8))

        # Multi-line input box
        self.input_box = tk.Text(input_frame, height=3, wrap="word")
        self.input_box.pack(side="left", fill="both", expand=True)
        self.input_box.bind("<Return>", self.on_send)          # Enter = send
        self.input_box.bind("<Shift-Return>", self.on_newline) # Shift+Enter = newline

        buttons_panel = ttk.Frame(input_frame)
        buttons_panel.pack(side="left", padx=(4, 0))
        ttk.Button(buttons_panel, text="Import Transcript", command=self.import_practice_log).pack(fill="x", pady=(0, 4))
        ttk.Button(buttons_panel, text="Send", command=self.on_send).pack(fill="x")

        # Intro text
        self.append_line(
            "System",
            "AI chat ready. The model can see your base language text and the current lexicon summary.\n"
            "Explain what you want to add or change. It will update the dictionary for you.",
            role="system",
        )

    # ---------- Chat helpers ---------- #

    def append_line(self, speaker, text, role="system"):
        """Append a line with a style tag and keep transcript size under MAX_CHARS."""
        self.chat_box.config(state="normal")
        prefix = f"{speaker}: "
        self.chat_box.insert(tk.END, prefix + text + "\n\n", role)

        # Trim old content if it gets too big
        try:
            count = int(self.chat_box.count("1.0", "end-1c", "chars")[0])
            if count > self.MAX_CHARS:
                # delete oldest extra chars
                extra = count - self.MAX_CHARS
                self.chat_box.delete("1.0", f"1.0+{extra}c")
        except Exception:
            pass

        self.chat_box.see(tk.END)
        self.chat_box.config(state="disabled")

    def on_newline(self, event=None):
        """Allow Shift+Enter to insert a newline in the input box."""
        self.input_box.insert(tk.INSERT, "\n")
        return "break"

    def on_send(self, event=None):
        # Grab text from the multi-line input
        user_text = self.input_box.get("1.0", "end-1c").strip()
        if not user_text:
            return "break"  # prevent blank lines on Enter

        # Clear input box
        self.input_box.delete("1.0", tk.END)

        # Show user message
        self.append_line("You", user_text, role="user")

        # Call AI
        reply, err = self.app.call_ai(user_text)
        if err:
            self.append_line("Error", err, role="error")
        elif reply:
            self.append_line("AI", reply, role="ai")

        return "break"  # stop the default newline behavior

    def import_practice_log(self):
        path = filedialog.askopenfilename(
            title="Import Practice Log",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8").strip()
        except Exception as exc:
            messagebox.showerror("Import Error", f"Failed to read log:\n{exc}")
            return

        preface = (
            "PRACTICE CONVERSATION LOG\n"
            "Use this transcript to craft any new or updated lexicon entries it implies:\n\n"
        )
        existing = self.input_box.get("1.0", "end-1c").strip()
        if existing:
            preface = existing + "\n\n---\n" + preface

        self.input_box.delete("1.0", tk.END)
        self.input_box.insert("1.0", preface + text + "\n\n--- END LOG ---\n")
        messagebox.showinfo("Log Imported", f"Conversation log injected into the prompt from:\n{path}")


def main():
    root = tk.Tk()
    app = LexiconApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
