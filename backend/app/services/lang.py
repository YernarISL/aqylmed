"""Два языка интерфейса и поиска: русский и английский.

Многоязычные эмбеддинги Gemini находят текст и через язык, но хуже: замер на протоколах —
вопрос на «чужом» языке получает сходство на 0.04–0.07 ниже, чем тот же вопрос на языке документа.
Для чата по учебникам (порог 0.75) это значит «информация не найдена» почти на каждый русский
вопрос к английскому учебнику. Поэтому вопрос переводится на язык документов, и поиск идёт
по обоим вариантам (берётся лучшее сходство).

Квота: перевод — только когда язык вопроса отличается от языка документов, отдельной лёгкой
моделью (своя квота у Gemini), с кэшем. Ошибка перевода не ломает поиск — ищем по оригиналу.
"""
import logging
import re
from functools import lru_cache

from app import config, prompts
from app.services import llm

log = logging.getLogger("aqylmed.lang")

LANGS = ("ru", "en")
_CYR = re.compile(r"[а-яё]", re.I)
_LAT = re.compile(r"[a-z]", re.I)


def detect(text: str) -> str:
    """'ru', если кириллицы среди букв больше трети, иначе 'en'."""
    cyr = len(_CYR.findall(text or ""))
    lat = len(_LAT.findall(text or ""))
    return "ru" if cyr and cyr * 2 >= lat else "en"


def corpus_langs(texts) -> set[str]:
    return {detect(t) for t in texts}


@lru_cache(maxsize=4096)
def translate_query(text: str, target: str) -> str | None:
    """Перевод поискового запроса. None — перевод не нужен или не удался (ищем по оригиналу)."""
    if target not in LANGS or detect(text) == target or not config.RAG_TRANSLATE_QUERIES or llm.is_mock():
        return None
    try:
        out = llm.generate(
            prompts.TRANSLATE_QUERY_SYSTEM.format(target=_NAMES[target]),
            [("user", text)],
            max_tokens=200,
            temperature=0.0,
            model=config.GEMINI_TRANSLATE_MODEL,
        )
    except llm.LLMError as e:
        log.warning("query translation failed: %s", e)
        return None
    out = out.strip().strip('"«»').strip()
    return out if out and out.lower() != text.strip().lower() else None


def query_variants(text: str, doc_langs: set[str]) -> list[str]:
    """Оригинал + перевод на каждый язык документов, отличный от языка вопроса."""
    variants = [text]
    for target in sorted(doc_langs - {detect(text)}):
        tr = translate_query(text, target)
        if tr and tr not in variants:
            variants.append(tr)
    return variants


_NAMES = {"ru": "Russian", "en": "English"}
