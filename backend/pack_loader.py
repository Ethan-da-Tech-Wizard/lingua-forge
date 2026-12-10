"""Universal multi-language pack loader and deterministic grammar-law localizer.

Any language pack under `packs/<lang_code>/` can act as:
- `ui_lang` (the operational interface language)
- `target_lang` (the translation / study / validation language)
- or both simultaneously.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class PackRegistry:
    def __init__(self, packs_dir: Path) -> None:
        self.packs_dir = packs_dir
        self.manifests: dict[str, dict[str, Any]] = {}
        self.ui_strings: dict[str, dict[str, Any]] = {}
        self.grammar_laws: dict[str, dict[str, Any]] = {}
        self.sentence_rules: dict[str, dict[str, Any]] = {}
        self.courses: dict[str, dict[str, Any]] = {}  # key: "{src}_to_{dst}"
        self.reload()

    def reload(self) -> None:
        self.manifests.clear()
        self.ui_strings.clear()
        self.grammar_laws.clear()
        self.sentence_rules.clear()
        self.courses.clear()

        if not self.packs_dir.exists():
            return

        for pack_path in sorted(self.packs_dir.iterdir()):
            if not pack_path.is_dir():
                continue
            manifest_file = pack_path / "manifest.json"
            if not manifest_file.exists():
                continue
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            lang_code = manifest["lang_code"]
            self.manifests[lang_code] = manifest

            ui_file = pack_path / "ui_strings.json"
            if ui_file.exists():
                self.ui_strings[lang_code] = json.loads(ui_file.read_text(encoding="utf-8"))

            laws_file = pack_path / "grammar_laws.json"
            if laws_file.exists():
                self.grammar_laws[lang_code] = json.loads(laws_file.read_text(encoding="utf-8"))

            rules_file = pack_path / "sentence_rules.json"
            if rules_file.exists():
                self.sentence_rules[lang_code] = json.loads(rules_file.read_text(encoding="utf-8"))

            courses_dir = pack_path / "courses"
            if courses_dir.exists():
                for cdir in sorted(courses_dir.iterdir()):
                    cfile = cdir / "course.json"
                    if cdir.is_dir() and cfile.exists():
                        course_data = json.loads(cfile.read_text(encoding="utf-8"))
                        course_key = cdir.name
                        self.courses[course_key] = course_data

    def list_languages(self) -> list[dict[str, Any]]:
        return list(self.manifests.values())

    def get_ui_strings(self, ui_lang: str) -> dict[str, str]:
        fallback_chain = [ui_lang]
        if ui_lang in self.manifests:
            fallback_chain.extend(self.manifests[ui_lang].get("fallback_chain", []))
        if "en" not in fallback_chain:
            fallback_chain.append("en")

        merged: dict[str, str] = {}
        for lang in reversed(fallback_chain):
            data = self.ui_strings.get(lang, {})
            merged.update(data.get("strings", {}))
        return merged

    def resolve_law(self, law_id: str, ui_lang: str = "en") -> dict[str, Any] | None:
        """Resolve a canonical grammar law ID into the user's chosen `ui_lang`.

        Deterministic resolution order:
        1. UI pack's `law_l10n[law_id]`
        2. Owner pack's inline `l10n[lang]` walking `[ui_lang, *fallback_chain]`
        3. Owner pack's `default_l10n`, then `owner_lang`, then first available locale.
        """
        owner_lang = law_id.split(".")[0]
        owner_pack = self.grammar_laws.get(owner_lang)
        if not owner_pack:
            return None
        law = owner_pack.get("laws", {}).get(law_id)
        if not law:
            return None

        resolved_l10n: dict[str, Any] | None = None
        resolved_locale = ui_lang

        # 1. Check UI pack external localization
        ui_pack = self.ui_strings.get(ui_lang, {})
        if law_id in ui_pack.get("law_l10n", {}):
            resolved_l10n = ui_pack["law_l10n"][law_id]

        # 2. Walk inline l10n with fallback chain
        if resolved_l10n is None:
            chain = [ui_lang]
            if ui_lang in self.manifests:
                chain.extend(self.manifests[ui_lang].get("fallback_chain", []))
            default_l10n = owner_pack.get("default_l10n", "en")
            for cand in (default_l10n, owner_lang, "en"):
                if cand not in chain:
                    chain.append(cand)

            inline_map = law.get("l10n", {})
            for cand in chain:
                if cand in inline_map:
                    resolved_l10n = inline_map[cand]
                    resolved_locale = cand
                    break
            if resolved_l10n is None and inline_map:
                resolved_locale = next(iter(inline_map))
                resolved_l10n = inline_map[resolved_locale]

        resolved_l10n = resolved_l10n or {}
        example_translations = resolved_l10n.get("example_translations", {})
        examples = []
        for ex in law.get("examples", []):
            ex_copy = dict(ex)
            if ex["id"] in example_translations:
                ex_copy["translation"] = example_translations[ex["id"]]
            examples.append(ex_copy)

        return {
            "id": law["id"],
            "owner_lang": law["owner_lang"],
            "domain": law["domain"],
            "cefr": law.get("cefr", "A1"),
            "tags": law.get("tags", []),
            "pattern": law.get("pattern", ""),
            "related_laws": law.get("related_laws", []),
            "resolved_locale": resolved_locale,
            "available_locales": sorted(law.get("l10n", {}).keys()),
            "title": resolved_l10n.get("title", law["id"]),
            "summary": resolved_l10n.get("summary", ""),
            "explanation": resolved_l10n.get("explanation", ""),
            "examples": examples,
        }

    def list_laws(self, target_lang: str, ui_lang: str = "en", domain: str | None = None) -> list[dict[str, Any]]:
        owner_pack = self.grammar_laws.get(target_lang, {})
        results: list[dict[str, Any]] = []
        for law_id, raw in owner_pack.get("laws", {}).items():
            if domain and raw.get("domain") != domain:
                continue
            resolved = self.resolve_law(law_id, ui_lang=ui_lang)
            if resolved:
                results.append(resolved)
        return results

    def list_courses(self) -> list[dict[str, Any]]:
        out = []
        for key, course in self.courses.items():
            out.append(
                {
                    "id": key,
                    "source_lang": course["source_lang"],
                    "target_lang": course["target_lang"],
                    "audience_label": course["audience_label"],
                    "title": course["title"],
                    "duration_minutes": course.get("duration_minutes", 60),
                    "module_count": len(course.get("modules", [])),
                }
            )
        return out

    def get_course(self, course_id: str) -> dict[str, Any] | None:
        return self.courses.get(course_id)
