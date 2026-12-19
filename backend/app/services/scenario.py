"""«Сценарий болезни» для виртуального пациента: RAG по клиническому протоколу диагноза кейса.

Зачем: лист фактов кейса не может перечислить всё. Раньше на вопрос о том, чего в листе нет,
пациент отвечал «нет, такого не было», даже если по протоколу это типичная жалоба при его болезни.
Теперь у пациента два источника правды:
  1) лист фактов кейса — главный, всегда побеждает (в т.ч. negative_symptoms);
  2) фрагменты протокола МЗ РК по ЕГО диагнозу (жалобы, анамнез, клиника) — только если факты молчат.

Защита от выдумок — не только промпт. Модель обязана вернуть, на что опирается ответ
(basis + дословная цитата evidence), и verify() проверяет цитату по реальному тексту.
Ответ без подтверждения заменяется нейтральным. Плюс проверка на «проболтался о диагнозе».

Хранилище — таблица scenario_chunks + матрица numpy в памяти на каждый кейс (как в rag.py).
Наполняется скриптом: python -m scripts.load_protocols
"""
import logging
import re
import threading
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from sqlalchemy import func, select

from app import config
from app.db import SessionLocal
from app.models import ScenarioChunk
from app.schemas import CaseTemplate
from app.services import icd10, lang, llm

log = logging.getLogger("aqylmed.scenario")


def min_similarity() -> float:
    """Mock-эмбеддинги («мешок слов») дают меньшие значения, поэтому для них свой порог."""
    return 0.15 if llm.is_mock() else config.SCENARIO_MIN_SIMILARITY


# ============================================================ Поиск по протоколу кейса


@dataclass
class ScenarioHit:
    chunk_id: int
    protocol_title: str
    section: str
    page: int | None
    text: str
    similarity: float


class ScenarioIndex:
    """Эмбеддинги фрагментов по кейсам. Кэш сверяется с БД (count, max id): после load_protocols
    перезапуск сервера не нужен."""

    def __init__(self):
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[tuple, np.ndarray, list[tuple], set[str]]] = {}

    def invalidate(self):
        with self._lock:
            self._cache.clear()

    def _get(self, case_code: str) -> tuple[np.ndarray, list[tuple], set[str]]:
        with SessionLocal() as db:
            sig = tuple(db.execute(
                select(func.count(ScenarioChunk.id), func.max(ScenarioChunk.id))
                .where(ScenarioChunk.case_code == case_code)
            ).one())
            with self._lock:
                cached = self._cache.get(case_code)
                if cached and cached[0] == sig:
                    return cached[1], cached[2], cached[3]
            rows = db.execute(
                select(ScenarioChunk.id, ScenarioChunk.protocol_title, ScenarioChunk.section,
                       ScenarioChunk.page, ScenarioChunk.text, ScenarioChunk.embedding)
                .where(ScenarioChunk.case_code == case_code)
                .order_by(ScenarioChunk.id)
            ).all()
        meta = [tuple(r[:5]) for r in rows]
        matrix = np.array([r[5] for r in rows], dtype=np.float32) if rows else np.zeros((0, 1), np.float32)
        langs = lang.corpus_langs(m[4] for m in meta)
        with self._lock:
            self._cache[case_code] = (sig, matrix, meta, langs)
        return matrix, meta, langs

    def has(self, case_code: str) -> bool:
        return bool(self._get(case_code)[1])

    def search(self, case_code: str, query: str, k: int = config.SCENARIO_TOP_K) -> list[ScenarioHit]:
        matrix, meta, langs = self._get(case_code)
        if not meta:
            return []
        # Протоколы русские: английский вопрос переводится, ищем по обоим вариантам (лучшее сходство)
        vectors = [_query_vector(v) for v in lang.query_variants(query, langs)]
        if vectors[0].shape[0] != matrix.shape[1]:
            raise llm.LLMError("Embedding size changed — re-run scripts.load_protocols")
        sims = np.max(np.stack([matrix @ q for q in vectors]), axis=0)
        top = np.argsort(-sims)[:k]
        thr = min_similarity()
        return [ScenarioHit(*meta[i], similarity=float(sims[i])) for i in top if sims[i] >= thr]


@lru_cache(maxsize=2048)
def _query_vector(query: str) -> np.ndarray:
    """Одинаковые вопросы (а студенты задают их постоянно) не тратят квоту эмбеддингов повторно."""
    return llm.embed([query], task="query")[0]


index = ScenarioIndex()


def retrieve(t: CaseTemplate, question: str) -> list[ScenarioHit]:
    if not config.SCENARIO_ENABLED:
        return []
    try:
        return index.search(t.code, question)
    except llm.LLMError as e:  # нет сети/квоты — пациент отвечает только по листу фактов
        log.warning("scenario retrieval failed for %s: %s", t.code, e)
        return []


def format_excerpts(hits: list[ScenarioHit]) -> str:
    if not hits:
        return "(no relevant excerpts for this question)"
    return "\n\n".join(f"[{i}] ({h.section or h.protocol_title})\n{h.text}" for i, h in enumerate(hits, 1))


# ============================================================ Проверка ответа (grounding)

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)
_EVIDENCE_MIN_COVERAGE = 0.8
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")


def _tokens(text: str) -> list[str]:
    return [w.lower() for w in _TOKEN_RE.findall(text or "")]


def coverage(evidence: str, source: str) -> float:
    """Какая доля слов цитаты реально есть в источнике (устойчиво к пунктуации и переносам PDF)."""
    ev = _tokens(evidence)
    if not ev:
        return 0.0
    src = set(_tokens(source))
    return sum(w in src for w in ev) / len(ev)


def _stem(word: str) -> str:
    return word[:7] if len(word) > 7 else word


# Слова из названий диагнозов, которые пациент вправе произносить (их стемы не считаются утечкой)
_GENERIC_WORDS = (
    "acute chronic secondary unspecified other without with blood loss segment calculus gallbladder "
    "острый острая острым хроническая неуточнённый неуточненный взрослых сегмента подъема подъёма "
    "вторичная вследствие потери крови другой другие простая классическая камни желчного пузыря"
).split()


def leak_terms(t: CaseTemplate, protocol_titles: list[str], facts_text: str) -> set[str]:
    """Слова названия диагноза/протокола, которых нет в листе фактов: пациент не должен их произносить."""
    facts = {_stem(w) for w in _tokens(facts_text)}
    generic = {_stem(w) for w in _GENERIC_WORDS}
    names = [t.diagnosis.name, icd10.name_ru(t.diagnosis.code) or "", *protocol_titles]
    words = [w for n in names for w in _tokens(n)]
    return {_stem(w) for w in words if len(w) >= 5 and _stem(w) not in facts and _stem(w) not in generic}


@dataclass
class Verdict:
    answer: str
    basis: str           # facts / scenario / none / rejected
    reason: str = ""
    evidence: str = ""
    excerpt: ScenarioHit | None = None


def verify(raw: dict, *, facts_text: str, hits: list[ScenarioHit], leak: set[str],
           neutral: str, unsure: str) -> Verdict:
    answer = str(raw.get("answer") or "").strip()
    basis = str(raw.get("basis") or "none").strip().lower()
    evidence = str(raw.get("evidence") or "").strip()
    if not answer:
        return Verdict(unsure, "rejected", "empty answer")

    answer_stems = {_stem(w) for w in _tokens(answer)}
    if answer_stems & leak:
        return Verdict(unsure, "rejected", f"diagnosis leak: {sorted(answer_stems & leak)}")

    # Источник определяется по тому, где цитата реально нашлась: модель иногда путает basis
    # (например, пишет "facts", а цитирует протокол) — заявленный basis только приоритет.
    in_facts = coverage(evidence, facts_text) >= _EVIDENCE_MIN_COVERAGE
    best = max(hits, key=lambda h: coverage(evidence, h.text), default=None)
    in_scenario = best is not None and coverage(evidence, best.text) >= _EVIDENCE_MIN_COVERAGE

    if basis in ("facts", "scenario"):
        if in_facts and (basis == "facts" or not in_scenario):
            return Verdict(answer, "facts", evidence=evidence)
        if in_scenario:
            foreign = set(_NUM_RE.findall(answer)) - set(_NUM_RE.findall(facts_text))
            if foreign:  # цифры, которых нет в листе фактов, могли прийти только из протокола
                return Verdict(neutral, "rejected", f"numbers taken from the protocol: {sorted(foreign)}", evidence)
            return Verdict(answer, "scenario", evidence=evidence, excerpt=best)
        if basis == "facts":
            return Verdict(unsure, "rejected", "evidence not found in the fact sheet or excerpts", evidence)
        return Verdict(neutral, "rejected", "evidence not found in the retrieved protocol excerpts", evidence)

    # basis = none: короткий нейтральный ответ без новых подробностей
    if len(answer.split()) > 25:
        return Verdict(neutral, "rejected", "long answer without a source")
    return Verdict(answer, "none")
