import json
from pathlib import Path

LEX_PATH = Path("dragon_lexicon.json")

def main():
    # 1) Backup
    backup_path = LEX_PATH.with_suffix(".backup.json")
    backup_path.write_text(LEX_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Backup written to {backup_path}")

    raw = json.loads(LEX_PATH.read_text(encoding="utf-8"))
    entries = raw.get("entries", [])

    merged = {}

    for e in entries:
        e = dict(e)  # shallow copy

        # --- Normalize field names ---
        pos = e.get("part_of_speech") or e.get("pos")
        if pos:
            e["part_of_speech"] = pos

        gloss = e.get("english_gloss") or e.get("gloss_en") or e.get("gloss")
        if gloss:
            e["english_gloss"] = gloss

        # Drop legacy keys
        e.pop("pos", None)
        e.pop("gloss", None)
        e.pop("gloss_en", None)

        headword = (e.get("headword") or "").strip()
        if not headword:
            continue

        # Ensure id
        eid = (e.get("id") or headword).strip()
        e["id"] = eid

        key = headword.lower()

        if key in merged:
            existing = merged[key]

            # Merge: keep existing, fill missing from new
            for k, v in e.items():
                if v in (None, "", [], {}):
                    continue

                if k == "tags":
                    tags = set(existing.get("tags") or []) | set(v or [])
                    existing["tags"] = sorted(tags)
                elif k == "examples":
                    ex = (existing.get("examples") or []) + (v or [])
                    # (optional) unique examples
                    seen = set()
                    uniq = []
                    for ex_item in ex:
                        tup = (ex_item.get("dragon"), ex_item.get("english"))
                        if tup in seen:
                            continue
                        seen.add(tup)
                        uniq.append(ex_item)
                    existing["examples"] = uniq
                elif k == "created_at":
                    # keep the oldest timestamp
                    if not existing.get("created_at"):
                        existing["created_at"] = v
                else:
                    if not existing.get(k):
                        existing[k] = v
        else:
            merged[key] = e

    # Sort nicely by headword
    cleaned = {
        "entries": sorted(
            merged.values(),
            key=lambda ent: (ent.get("headword") or ent.get("id") or "").lower()
        )
    }

    LEX_PATH.write_text(json.dumps(cleaned, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Cleaned lexicon written back to {LEX_PATH}")
    print(f"Total entries: {len(cleaned['entries'])}")

if __name__ == "__main__":
    main()
