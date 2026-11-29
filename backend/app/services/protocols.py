"""Разбор клинических протоколов МЗ РК (PDF / TXT) для «сценария болезни» виртуального пациента.

Пациенту нужна только та часть протокола, которую человек может сам почувствовать или рассказать:
определение, жалобы, анамнез, клиническая картина. Поэтому из протокола вырезается диагностическая
часть («Определение» … до «Тактика лечения»), а из неё убирается дифференциальная диагностика:
там описаны симптомы ДРУГИХ болезней, и пациент не должен их «присвоить».

Здесь нет сети и БД — только текст, поэтому всё покрыто офлайн-тестами.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from app import config
from app.services.rag import chunk_text, extract_pages

_ICD_RE = re.compile(r"\b([A-Z])\s?(\d{2})(?:\.(\d{1,2}))?")
_TITLE_RE = re.compile(r"КЛИНИЧЕСКИЙ\s+ПРОТОКОЛ[^\n]*\n(.{3,300}?)\n\s*(?:\d\.|1\.|Содержание)", re.S | re.I)

# Начало полезной части: «Определение:» / «1.7 Определение [1,2]:» (строка оглавления без двоеточия не подходит)
_START_RE = re.compile(r"Определение\s*(?:\[[^\]]*\])?\s*[:.]", re.I)
# Конец: первый раздел про лечение / реабилитацию
_END_RE = re.compile(
    r"^\s*(?:\d+\)|\d+(?:\.\d+)*\.?)?\s*(?:ТАКТИКА\s+(?:ЛЕЧЕНИЯ|РЕАБИЛИТАЦИИ)|Тактика\s+(?:лечения|реабилитации))",
    re.M,
)
# Дифференциальная диагностика: вырезаем до следующего крупного раздела
_DIFF_RE = re.compile(r"Дифференциальн\w*\s+диагно\w*", re.I)
_NEXT_SECTION_RE = re.compile(r"^[ \t]*(?:\d+\.[ \t]+[А-ЯЁ]{4}|\d+\)[ \t]+\S|\d+\.\d+\.?[ \t]+\S)", re.M)
_REHAB_RE = re.compile(r"РЕАБИЛИТАЦИ", re.I)


@dataclass
class Protocol:
    path: str
    title: str
    icd_codes: list[str]
    is_rehabilitation: bool
    # [(page, section, text)] — диагностическая часть, без дифф. диагноза
    passages: list[tuple[int | None, str, str]] = field(default_factory=list)

    def chunks(self) -> list[tuple[int | None, str, str]]:
        """Куски для индекса. Без разделов про анализы/инструментальные методы и без таблиц с цифрами:
        пациент не знает результатов обследований (они выдаются только из шаблона кейса)."""
        out = []
        for page, section, text in self.passages:
            if _SKIP_SECTION_RE.search(section):
                continue
            for c in chunk_text(text, config.SCENARIO_CHUNK_CHARS, 120):
                if len(c) > 80 and _digit_share(c) < 0.06:
                    out.append((page, section, c))
        return out


_SKIP_SECTION_RE = re.compile(r"Лаборатор|Инструментал|консультац|алгоритм|Шкала|Оценка данных", re.I)


def _digit_share(text: str) -> float:
    return sum(ch.isdigit() for ch in text) / max(len(text), 1)


# ---------------------------------------------------------------- чтение файла


def read_pages(path: str | Path) -> list[dict]:
    """[{page, text}] для PDF (номер страницы как в файле) или одна «страница» без номера для TXT."""
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        return [{"page": p["page"], "text": p["text"]} for p in extract_pages(str(path))]
    if path.suffix.lower() == ".txt":
        return [{"page": None, "text": path.read_text(encoding="utf-8-sig")}]
    raise ValueError(f"Unsupported protocol format: {path.suffix} (use PDF or UTF-8 TXT; .doc → save as .txt)")


# ---------------------------------------------------------------- метаданные


def parse_title(text: str) -> str:
    m = _TITLE_RE.search(text[:6000])
    if not m:
        return ""
    title = re.sub(r"\s+", " ", m.group(1)).strip(" «»\"")
    return title[:200]


def parse_icd_codes(text: str) -> list[str]:
    """Коды из раздела «Код(ы) МКБ-10» (до «Дата разработки» / «Сокращения» / «Пользователи»).
    «МКБ» встречается и в оглавлении — берём первый блок, в котором реально есть коды."""
    for m in re.finditer("МКБ", text[:20000]):
        tail = text[m.start() : m.start() + 4000]
        end = re.search(r"Дата разработки|Сокращения|Пользователи протокола", tail)
        block = tail[: end.start()] if end else tail
        codes = []
        for letter, num, sub in _ICD_RE.findall(block):
            code = f"{letter}{num}" + (f".{sub}" if sub else "")
            if code not in codes:
                codes.append(code)
        if codes:
            return codes
    return []


def matches_case(protocol_codes: list[str], case_codes: list[str]) -> bool:
    """Протокол подходит кейсу, если совпал код или рубрика: K35 в протоколе покрывает K35.8 в кейсе."""
    pc = set(protocol_codes)
    return any(c in pc or c.split(".")[0] in pc for c in case_codes)


# ---------------------------------------------------------------- диагностическая часть


def _diagnostic_span(full: str) -> tuple[int, int]:
    s = _START_RE.search(full)
    start = s.start() if s else 0
    e = _END_RE.search(full, start)
    end = e.start() if e else len(full)
    return start, end


def _differential_ranges(full: str, start: int, end: int) -> list[tuple[int, int]]:
    """Диапазоны дифференциальной диагностики внутри [start, end) — их пациенту видеть нельзя."""
    ranges, pos = [], start
    for m in _DIFF_RE.finditer(full, start, end):
        if m.start() < pos:
            continue
        nxt = _NEXT_SECTION_RE.search(full, m.end() + 1, end)
        stop = nxt.start() if nxt else end
        ranges.append((m.start(), stop))
        pos = stop
    return ranges


_SECTION_LINE_RE = re.compile(
    r"^[ \t]*((?:\d+(?:\.\d+)*\.?|\d+\))[ \t]+[^\n]{3,80}|(?:Жалобы|Анамнез|Физикальн|Клиническ|Определение|Классификац)[^\n]{0,70})$",
    re.M,
)


def parse(path: str | Path) -> Protocol:
    pages = read_pages(path)
    full = "\n".join(p["text"] for p in pages)
    title = parse_title(full) or Path(path).stem
    proto = Protocol(
        path=str(path),
        title=title,
        icd_codes=parse_icd_codes(full),
        is_rehabilitation=bool(_REHAB_RE.search(title)),
    )

    start, end = _diagnostic_span(full)
    excluded = _differential_ranges(full, start, end)

    # Границы сегментов: начала страниц и заголовки разделов. У сегмента одна страница и один раздел.
    cuts: dict[int, tuple[str, object]] = {}
    pos = 0
    for p in pages:
        cuts[pos] = ("page", p["page"])
        pos += len(p["text"]) + 1
    for m in _SECTION_LINE_RE.finditer(full):
        cuts.setdefault(m.start(), ("section", re.sub(r"\s+", " ", m.group(1)).strip(" :")[:120]))
    marks = sorted(cuts)

    page, section = None, title
    for i, at in enumerate(marks):
        kind, value = cuts[at]
        if kind == "page":
            page = value
            # заголовок может стоять в самом начале страницы
            m = _SECTION_LINE_RE.match(full, at)
            if m:
                section = re.sub(r"\s+", " ", m.group(1)).strip(" :")[:120]
        else:
            section = value
        seg_end = marks[i + 1] if i + 1 < len(marks) else len(full)
        lo, hi = max(at, start), min(seg_end, end)
        if lo >= hi:
            continue
        for x0, x1 in excluded:  # вырезаем дифф. диагноз
            if x0 <= lo < x1:
                lo = x1
            if lo < x0 < hi:
                hi = x0
        text = full[lo:hi].strip() if lo < hi else ""
        if text:
            proto.passages.append((page, section, text))
    return _merge(proto)


def _merge(proto: Protocol) -> Protocol:
    """Соседние короткие сегменты одного раздела и страницы склеиваем — иначе куски по 2 строки."""
    merged: list[tuple[int | None, str, str]] = []
    for page, section, text in proto.passages:
        if merged and merged[-1][0] == page and (merged[-1][1] == section or len(merged[-1][2]) < 200):
            p0, s0, t0 = merged[-1]
            merged[-1] = (p0, s0, f"{t0}\n{text}")
        else:
            merged.append((page, section, text))
    proto.passages = merged
    return proto
