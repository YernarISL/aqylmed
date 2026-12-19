"""Виртуальный пациент (US-02, US-03).

Главная защита от галлюцинаций — LLM получает только «лист фактов» (fact sheet):
диагноз, результаты анализов и ключевые вопросы туда не попадают. Чего модель не знает —
того она не сможет проболтать (US-03, бизнес-правило 1).
"""
import json
import random
import re
from concurrent.futures import ThreadPoolExecutor

from app import prompts
from app.schemas import CaseTemplate
from app.services import llm, scenario

_pool = ThreadPoolExecutor(max_workers=8)

DIAGNOSIS_REPLY = "I hoped you could tell me, doctor."
NEUTRAL_REPLY = "No, nothing like that."
LLM_DOWN_REPLY = "Sorry, doctor, could you repeat the question?"
UNSURE_REPLY = "I'm not sure, doctor."

_CYRILLIC = re.compile(r"[а-яё]", re.I)
_RU = {
    DIAGNOSIS_REPLY: "Я надеялся, что вы мне скажете, доктор.",
    NEUTRAL_REPLY: "Нет, ничего такого.",
    LLM_DOWN_REPLY: "Извините, доктор, повторите, пожалуйста, вопрос.",
    UNSURE_REPLY: "Не знаю, доктор, не могу сказать.",
}


def _norm(text: str) -> str:
    return re.sub(r"[\s.!?,]+", " ", text.lower()).strip()


_RU_BY_NORM = {_norm(en): ru for en, ru in _RU.items()}


def localized(reply: str, question: str) -> str:
    """Шаблонные ответы — на языке вопроса (студент может спрашивать по-русски).
    Модель иногда дословно копирует английскую фразу из промпта даже на русский вопрос —
    поэтому сравнение без учёта регистра и знаков препинания."""
    if not _CYRILLIC.search(question):
        return reply
    return _RU_BY_NORM.get(_norm(reply), reply)


# ---------------------------------------------------------------- генерация пациента


def generate_patient(t: CaseTemplate, rng: random.Random | None = None) -> dict:
    """Возраст и витальные показатели — случайно внутри диапазонов шаблона (US-02, правило 2)."""
    rng = rng or random.Random()
    v = t.vitals
    systolic = rng.randint(int(v.systolic_bp.min), int(v.systolic_bp.max))
    diastolic = rng.randint(int(v.diastolic_bp.min), int(v.diastolic_bp.max))
    diastolic = min(diastolic, systolic - 20)  # физиологически: пульсовое давление ≥ 20
    diastolic = max(diastolic, int(v.diastolic_bp.min))
    return {
        "name": t.patient.name,
        "sex": t.patient.sex,
        "age": rng.randint(int(t.patient.age.min), int(t.patient.age.max)),
        "occupation": t.patient.occupation,
        "vitals": {
            "temperature_c": round(rng.uniform(v.temperature_c.min, v.temperature_c.max), 1),
            "heart_rate_bpm": rng.randint(int(v.heart_rate_bpm.min), int(v.heart_rate_bpm.max)),
            "blood_pressure": f"{systolic}/{diastolic}",
            "systolic_bp": systolic,
            "diastolic_bp": diastolic,
            "resp_rate": rng.randint(int(v.resp_rate.min), int(v.resp_rate.max)),
            "spo2_pct": rng.randint(int(v.spo2_pct.min), int(v.spo2_pct.max)),
        },
    }


def fact_sheet(t: CaseTemplate, patient: dict) -> dict:
    """Только то, что знает пациент. Витальные показатели и всё ниже «эталона» — скрыты."""
    return {
        "name": patient["name"],
        "age": patient["age"],
        "sex": patient["sex"],
        "occupation": patient["occupation"],
        "chief_complaint": t.chief_complaint,
        "history_present_illness": t.history_present_illness,
        "symptoms": [s.model_dump() for s in t.symptoms],
        "negative_symptoms": t.negative_symptoms,
        "past_medical_history": t.past_medical_history,
        "medications": t.medications,
        "allergies": t.allergies,
        "family_history": t.family_history,
        "social_history": t.social_history,
    }


# ---------------------------------------------------------------- ответ пациента


def answer(t: CaseTemplate, patient: dict, history: list[tuple[str, str]], question: str) -> str:
    return answer_detailed(t, patient, history, question)["answer"]


def answer_detailed(t: CaseTemplate, patient: dict, history: list[tuple[str, str]], question: str) -> dict:
    """Ответ пациента + на что он опирается: {"answer", "basis", "reason", "evidence", "excerpt"}.

    basis: facts — лист фактов; scenario — фрагмент протокола болезни; none — нейтральный ответ;
    rejected — модель ответила без подтверждения, ответ заменён нейтральным.
    """
    if llm.is_mock():
        return {"answer": localized(_mock_answer(t, patient, question), question), "basis": "mock", "reason": "", "evidence": "", "excerpt": None}

    facts = fact_sheet(t, patient)
    facts_text = json.dumps(facts, ensure_ascii=False, indent=2)
    hits = scenario.retrieve(t, question)
    system = prompts.PATIENT_SCENARIO_SYSTEM.format(
        fact_sheet=facts_text,
        excerpts=scenario.format_excerpts(hits),
        personality=t.personality,
    )
    try:
        raw = llm.parse_json(llm.generate(system, [*history, ("user", question)], json_mode=True,
                                          max_tokens=350, temperature=0.2))
    except (llm.LLMError, ValueError) as e:
        scenario.log.warning("patient LLM failed: %s", e)
        return {"answer": localized(LLM_DOWN_REPLY, question), "basis": "error", "reason": str(e)[:200],
                "evidence": "", "excerpt": None}

    titles = sorted({h.protocol_title for h in hits})
    v = scenario.verify(
        raw, facts_text=facts_text, hits=hits,
        leak=scenario.leak_terms(t, titles, facts_text),
        neutral=localized(NEUTRAL_REPLY, question), unsure=localized(UNSURE_REPLY, question),
    )
    if v.basis == "rejected":
        scenario.log.info("patient answer rejected (%s): %r", v.reason, raw.get("answer"))
    excerpt = None
    if v.excerpt:
        e = v.excerpt
        excerpt = {"protocol": e.protocol_title, "section": e.section, "page": e.page,
                   "similarity": round(e.similarity, 3), "text": e.text}
    return {"answer": localized(v.answer, question), "basis": v.basis, "reason": v.reason, "evidence": v.evidence,
            "excerpt": excerpt, "model_answer": raw.get("answer"),
            "retrieved": [round(h.similarity, 3) for h in hits]}


def answer_and_classify(
    t: CaseTemplate, patient: dict, history: list[tuple[str, str]], question: str
) -> tuple[str, list[str]]:
    """Ответ пациента и классификация вопроса идут параллельно — время ответа = max, а не сумма."""
    fut_answer = _pool.submit(answer, t, patient, history, question)
    categories = classify(t, question)
    return fut_answer.result(), categories


# ---------------------------------------------------------------- ключевые вопросы


def classify(t: CaseTemplate, question: str) -> list[str]:
    """К каким категориям ключевых вопросов относится вопрос (US-03, правило 3).

    1) ключевые слова из шаблона — быстро, без сети;
    2) если совпадений нет и LLM доступна — классификация по смыслу.
    """
    q = question.lower()
    matched = [kq.id for kq in t.key_questions if any(kw.lower() in q for kw in kq.keywords)]
    if matched or llm.is_mock():
        return matched
    cats = "\n".join(f"- {kq.id}: {kq.label}" for kq in t.key_questions)
    try:
        data = llm.generate_json(
            prompts.CLASSIFY_SYSTEM,
            prompts.CLASSIFY_USER.format(categories=cats, question=question),
            max_tokens=100,
            temperature=0.0,
        )
    except (llm.LLMError, ValueError):
        return []
    valid = {kq.id for kq in t.key_questions}
    return [c for c in data.get("categories", []) if c in valid]


# ---------------------------------------------------------------- mock-пациент

_DIAGNOSIS_RE = re.compile(r"diagnos|what do i have|what('s| is) wrong with me|диагноз|чем я болен|что со мной", re.I)
_STOP = {w[:5] for w in (
    "what when where which have does your you the and did any for with how that this there doctor "
    "tell about feel feeling been ever like please could would".split()
)}


def _mock_answer(t: CaseTemplate, patient: dict, question: str) -> str:
    """Офлайн-пациент: находит в листе фактов предложение с наибольшим пересечением слов."""
    if _DIAGNOSIS_RE.search(question):
        return DIAGNOSIS_REPLY
    q = set(llm.tokens(question)) - _STOP
    if not q:
        return NEUTRAL_REPLY

    facts: list[str] = []
    facts += re.split(r"(?<=[.!?])\s+", t.history_present_illness)
    facts += [f"{s.name}: {s.details}" for s in t.symptoms]
    facts += [f"No {n}." for n in t.negative_symptoms]
    facts += [
        f"Past illnesses: {t.past_medical_history}",
        f"Medications: {t.medications}",
        f"Allergies: {t.allergies}",
        f"Family history: {t.family_history}",
        f"Lifestyle, smoking, alcohol, work: {t.social_history}",
        f"I am {patient['age']} years old, I work as {patient['occupation']}.",
    ]
    best, best_score = None, 0
    for fact in facts:
        score = len(q & set(llm.tokens(fact)))
        if score > best_score:
            best, best_score = fact, score
    return best if best else NEUTRAL_REPLY
