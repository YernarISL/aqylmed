"""Сценарий болезни: разбор протоколов, индексация, поиск и проверка ответов пациента (офлайн, mock)."""
import json

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import ClinicCase
from app.schemas import CaseTemplate
from app.services import llm, patient, protocols, scenario
from scripts.load_protocols import load as load_protocols

PROTOCOL_TXT = """Одобрен Объединенной комиссией
КЛИНИЧЕСКИЙ ПРОТОКОЛ ДИАГНОСТИКИ И ЛЕЧЕНИЯ
ОСТРЫЙ АППЕНДИЦИТ
1. ВВОДНАЯ ЧАСТЬ
1.1 Коды МКБ-10: K35 Острый аппендицит K35.8 Другой острый аппендицит
1.2 Дата разработки протокола: 2014 год
1.3 Сокращения: УЗИ – ультразвуковое исследование
1.7 Определение: Острый аппендицит – острое воспаление червеобразного отростка.
2. МЕТОДЫ, ПОДХОДЫ И ПРОЦЕДУРЫ ДИАГНОСТИКИ
Жалобы:
боль появляется внезапно, начинается в эпигастрии, затем смещается в правую подвздошную область.
Характерны тошнота, однократная рвота, отсутствие аппетита, общая слабость и недомогание.
Пациенту легче лежать на правом боку с подтянутыми к животу ногами.
2.2 Дифференциальный диагноз
Почечная колика: резкая боль в пояснице, отдает в пах, частое болезненное мочеиспускание, кровь в моче.
3. ТАКТИКА ЛЕЧЕНИЯ НА АМБУЛАТОРНОМ УРОВНЕ
Запрещается вводить обезболивающие препараты до осмотра хирурга.
"""

REHAB_TXT = """КЛИНИЧЕСКИЙ ПРОТОКОЛ
ПО МЕДИЦИНСКОЙ РЕАБИЛИТАЦИИ после пневмонии
1. ВВОДНАЯ ЧАСТЬ
1.1 Код(ы) МКБ-10: J18.1 Долевая пневмония
1.2 Дата разработки протокола: 2020
1.7 Определение: реабилитация после перенесенной пневмонии, дыхательная гимнастика и ходьба.
"""


@pytest.fixture
def protocol_file(tmp_path):
    p = tmp_path / "appendicitis.txt"
    p.write_text(PROTOCOL_TXT, encoding="utf-8")
    return p


def _case(code: str) -> CaseTemplate:
    with SessionLocal() as db:
        return CaseTemplate(**db.scalar(select(ClinicCase).where(ClinicCase.code == code)).data)


# ---------------------------------------------------------------- разбор протокола


def test_protocol_metadata(protocol_file):
    pr = protocols.parse(protocol_file)
    assert pr.title == "ОСТРЫЙ АППЕНДИЦИТ"
    assert pr.icd_codes == ["K35", "K35.8"]
    assert not pr.is_rehabilitation


def test_protocol_keeps_complaints_drops_differential_and_treatment(protocol_file):
    text = " ".join(c[2] for c in protocols.parse(protocol_file).chunks())
    assert "смещается в правую подвздошную" in text
    assert "Почечная колика" not in text and "кровь в моче" not in text  # симптомы ДРУГОЙ болезни
    assert "обезболивающие" not in text                                     # лечение
    assert "Сокращения" not in text                                         # служебная часть


def test_icd_category_matches_case_code():
    assert protocols.matches_case(["K35", "K36"], ["K35.8"])
    assert protocols.matches_case(["I20.0"], ["I20.0"])
    assert not protocols.matches_case(["K80.0"], ["K35.8"])


# ---------------------------------------------------------------- индексация


def test_loader_links_by_icd_and_skips_unchanged(protocol_file, tmp_path):
    rehab = tmp_path / "rehab.txt"
    rehab.write_text(REHAB_TXT, encoding="utf-8")
    with SessionLocal() as db:
        stats = load_protocols(db, [protocol_file, rehab], out=lambda *_: None)
        assert stats == {"indexed": 1, "skipped": 1, "embedded_chunks": stats["embedded_chunks"]}
        assert stats["embedded_chunks"] > 0
        again = load_protocols(db, [protocol_file], out=lambda *_: None)
        assert again["embedded_chunks"] == 0  # тот же файл — квота эмбеддингов не тратится
    assert scenario.index.has("CASE-SURG-01")
    assert not scenario.index.has("CASE-IM-02")  # реабилитационный протокол не привязан


def test_retrieval_is_limited_to_case_protocol(protocol_file):
    with SessionLocal() as db:
        load_protocols(db, [protocol_file], out=lambda *_: None)
    hits = scenario.retrieve(_case("CASE-SURG-01"), "легче лежать на правом боку с подтянутыми ногами?")
    assert hits and "правом боку" in hits[0].text
    assert scenario.retrieve(_case("CASE-NEURO-01"), "легче лежать на правом боку?") == []


# ---------------------------------------------------------------- проверка ответа


FACTS = json.dumps({"age": 21, "history_present_illness": "The pain started yesterday around the belly button.",
                    "negative_symptoms": ["diarrhoea"]})
HIT = scenario.ScenarioHit(1, "ОСТРЫЙ АППЕНДИЦИТ", "Жалобы", 3,
                           "Пациенту легче лежать на правом боку с подтянутыми к животу ногами.", 0.7)
LEAK = {"аппенди", "appendi"}


def _verify(raw, hits=(HIT,)):
    return scenario.verify(raw, facts_text=FACTS, hits=list(hits), leak=LEAK, neutral="NEUTRAL", unsure="UNSURE")


def test_verify_accepts_answer_backed_by_facts():
    v = _verify({"answer": "It began near my belly button.", "basis": "facts",
                 "evidence": "The pain started yesterday around the belly button"})
    assert v.basis == "facts" and v.answer.startswith("It began")


def test_verify_rejects_invented_fact():
    v = _verify({"answer": "I also had a high fever for a week.", "basis": "facts",
                 "evidence": "high fever for a week"})
    assert v.basis == "rejected" and v.answer == "UNSURE"


def test_verify_accepts_answer_backed_by_protocol():
    v = _verify({"answer": "It's a bit easier when I lie on my right side and pull my knees up.",
                 "basis": "scenario", "evidence": "легче лежать на правом боку с подтянутыми к животу ногами"})
    assert v.basis == "scenario" and v.excerpt is HIT


def test_verify_fixes_mislabeled_basis():
    v = _verify({"answer": "Lying on my right side helps a bit.", "basis": "facts",
                 "evidence": "легче лежать на правом боку с подтянутыми к животу ногами"})
    assert v.basis == "scenario" and v.excerpt is HIT


def test_verify_rejects_protocol_quote_that_was_not_retrieved():
    v = _verify({"answer": "Yes, my lower back hurts a lot.", "basis": "scenario",
                 "evidence": "резкая боль в пояснице, отдает в пах"})
    assert v.basis == "rejected" and v.answer == "NEUTRAL"


def test_verify_blocks_diagnosis_leak():
    v = _verify({"answer": "I think it's appendicitis.", "basis": "none", "evidence": ""})
    assert v.basis == "rejected" and "leak" in v.reason


def test_verify_blocks_numbers_from_protocol():
    hit = scenario.ScenarioHit(2, "X", "Жалобы", 3, "температура тела повышается до 37,5-38 °С", 0.7)
    v = _verify({"answer": "My temperature was 38.", "basis": "scenario",
                 "evidence": "температура тела повышается до 37,5-38 °С"}, hits=[hit])
    assert v.basis == "rejected"


def test_leak_terms_ignore_words_already_in_facts():
    t = _case("CASE-NEURO-01")  # в анамнезе: у матери 'migraines'
    facts = json.dumps(patient.fact_sheet(t, patient.generate_patient(t)), ensure_ascii=False)
    leak = scenario.leak_terms(t, ["МИГРЕНЬ У ВЗРОСЛЫХ"], facts)
    assert "мигрень" in leak and "migrain" not in leak


def test_leak_terms_include_russian_diagnosis_but_not_common_words():
    t = _case("CASE-IM-03")
    facts = json.dumps(patient.fact_sheet(t, patient.generate_patient(t)), ensure_ascii=False)
    leak = scenario.leak_terms(t, [], facts)
    assert {"анемия", "железод"} <= leak                  # из русского названия по МКБ-10
    assert not {"крови", "потери", "вторичн"} & leak       # «крови в моче нет» — можно


def test_russian_diagnosis_name_is_blocked_without_protocol():
    t = _case("CASE-IM-02")  # протокола нет — защита только по названию из МКБ-10
    facts = json.dumps(patient.fact_sheet(t, patient.generate_patient(t)), ensure_ascii=False)
    leak = scenario.leak_terms(t, [], facts)
    v = scenario.verify({"answer": "Наверное, у меня пневмония.", "basis": "none", "evidence": ""},
                        facts_text=facts, hits=[], leak=leak, neutral="N", unsure="U")
    assert v.basis == "rejected" and "leak" in v.reason


# ---------------------------------------------------------------- пациент целиком (Gemini подменён)


def test_patient_uses_protocol_and_rejects_ungrounded(monkeypatch):
    t = _case("CASE-SURG-01")
    p = patient.generate_patient(t)
    replies = iter([
        {"answer": "Lying on my right side with knees up is a little easier.", "basis": "scenario",
         "evidence": "легче лежать на правом боку с подтянутыми к животу ногами", "excerpt": 1},
        {"answer": "Yes, and my back hurts and there is blood in my urine.", "basis": "scenario",
         "evidence": "кровь в моче", "excerpt": 1},
    ])
    monkeypatch.setattr(llm, "is_mock", lambda: False)
    monkeypatch.setattr(scenario, "retrieve", lambda *_: [HIT])
    monkeypatch.setattr(llm, "generate", lambda *a, **k: json.dumps(next(replies)))

    good = patient.answer_detailed(t, p, [], "Is any position easier?")
    assert good["basis"] == "scenario" and good["excerpt"]["section"] == "Жалобы"

    bad = patient.answer_detailed(t, p, [], "Скажите, что-то ещё беспокоит?")
    assert bad["basis"] == "rejected"
    assert bad["answer"] == patient.localized(patient.NEUTRAL_REPLY, "по-русски")


def test_patient_survives_llm_failure(monkeypatch):
    t = _case("CASE-SURG-01")

    def boom(*a, **k):
        raise llm.LLMError("429 RESOURCE_EXHAUSTED")

    monkeypatch.setattr(llm, "is_mock", lambda: False)
    monkeypatch.setattr(scenario, "retrieve", lambda *_: [])
    monkeypatch.setattr(llm, "generate", boom)
    r = patient.answer_detailed(t, patient.generate_patient(t), [], "Where does it hurt?")
    assert r["basis"] == "error" and r["answer"] == patient.LLM_DOWN_REPLY


def test_english_question_to_russian_protocol_is_translated(protocol_file, monkeypatch):
    from app.services import lang
    with SessionLocal() as db:
        load_protocols(db, [protocol_file], out=lambda *_: None)
    question = "Is it easier to lie on the right side with the legs pulled up?"
    assert scenario.retrieve(_case("CASE-SURG-01"), question) == []  # mock-эмбеддинги языков не связывают
    monkeypatch.setattr(lang, "translate_query",
                        lambda text, target: "легче лежать на правом боку с подтянутыми ногами?" if target == "ru" else None)
    hits = scenario.retrieve(_case("CASE-SURG-01"), question)
    assert hits and "правом боку" in hits[0].text


def test_template_reply_copied_in_english_is_localized(monkeypatch):
    """Живой Gemini на «Какой у вас диагноз?» вернул английскую фразу из промпта — переводим её."""
    t = _case("CASE-SURG-01")
    monkeypatch.setattr(llm, "is_mock", lambda: False)
    monkeypatch.setattr(scenario, "retrieve", lambda *_: [])
    monkeypatch.setattr(llm, "generate", lambda *a, **k: json.dumps(
        {"answer": "I hoped you could tell me, doctor", "basis": "none", "evidence": ""}))
    r = patient.answer_detailed(t, patient.generate_patient(t), [], "Какой у вас диагноз?")
    assert r["answer"] == "Я надеялся, что вы мне скажете, доктор."
    r = patient.answer_detailed(t, patient.generate_patient(t), [], "What is my diagnosis?")
    assert r["answer"] == "I hoped you could tell me, doctor"
