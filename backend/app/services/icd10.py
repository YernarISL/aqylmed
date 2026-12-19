"""Справочник МКБ-10 для выбора итогового диагноза (US-04).

Для MVP — подборка кодов по темам курса (app/data/icd10.json). Полный справочник
можно подложить в тот же файл в том же формате, код менять не нужно.
У каждого кода два названия: name (английское) и name_ru (русское, необязательное).
Поиск работает по коду и по обоим названиям; «ё» и «е» не различаются.
"""
import json
from functools import lru_cache
from pathlib import Path

ICD_PATH = Path(__file__).resolve().parent.parent / "data" / "icd10.json"


@lru_cache
def _codes() -> dict[str, dict]:
    items = json.loads(ICD_PATH.read_text(encoding="utf-8"))
    return {
        i["code"].upper(): {"code": i["code"].upper(), "name": i["name"], "name_ru": i.get("name_ru") or i["name"]}
        for i in items
    }


def _fold(text: str) -> str:
    return text.lower().replace("ё", "е")


def normalize(code: str) -> str:
    return code.strip().upper()


def exists(code: str) -> bool:
    return normalize(code) in _codes()


def name(code: str) -> str | None:
    item = _codes().get(normalize(code))
    return item["name"] if item else None


def name_ru(code: str) -> str | None:
    item = _codes().get(normalize(code))
    return item["name_ru"] if item else None


def search(q: str = "", limit: int = 20) -> list[dict]:
    """Автодополнение по коду (префикс) или по названию на английском/русском (все слова запроса)."""
    q = _fold(q.strip())
    items = list(_codes().values())
    if not q:
        result = items
    else:
        words = q.split()
        by_code = [i for i in items if i["code"].lower().startswith(q)]
        by_name = [
            i for i in items
            if i not in by_code and all(w in _fold(f'{i["name"]} {i["name_ru"]}') for w in words)
        ]
        result = by_code + by_name
    return [dict(i) for i in result[:limit]]
