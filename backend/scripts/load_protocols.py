"""Проиндексировать клинические протоколы как «сценарий болезни» для кейсов.

Протокол привязывается к кейсу автоматически по МКБ-10: код диагноза кейса (или accepted_codes)
есть в протоколе — точно или рубрикой (K35 в протоколе покрывает K35.8 в кейсе).
Реабилитационные протоколы пропускаются: в них нет клинической картины острой болезни.

Квота Gemini: эмбеддинги считаются один раз на файл (батчами по 100), а неизменённый файл
(тот же sha256) повторно не индексируется. --dry-run вообще не обращается к Gemini.

Запуск из backend/:
    python -m scripts.load_protocols                 # все PDF/TXT из data/protocols
    python -m scripts.load_protocols --dry-run       # только показать разбор и привязку к кейсам
    python -m scripts.load_protocols path/to/file.pdf --force
"""
import argparse
import hashlib
import sys
from pathlib import Path

from sqlalchemy import delete, select

from app import config
from app.db import SessionLocal, init_db
from app.models import ClinicCase, ScenarioChunk
from app.schemas import CaseTemplate
from app.services import llm, protocols, scenario


def _case_codes(case: ClinicCase) -> list[str]:
    t = CaseTemplate(**case.data)
    return [t.diagnosis.code, *t.accepted_codes]


def load(db, paths: list[Path], *, dry_run: bool = False, force: bool = False, out=print) -> dict:
    cases = list(db.scalars(select(ClinicCase).order_by(ClinicCase.code)))
    stats = {"indexed": 0, "skipped": 0, "embedded_chunks": 0}
    for path in paths:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if not (dry_run or force) and db.scalar(select(ScenarioChunk.id).where(
                ScenarioChunk.source_file == path.name, ScenarioChunk.source_hash == digest).limit(1)):
            out(f"{path.name}: без изменений (sha256), пропущен")  # даже PDF не разбираем — быстрый старт
            continue
        proto = protocols.parse(path)
        chunks = proto.chunks()
        matched = [c for c in cases if protocols.matches_case(proto.icd_codes, _case_codes(c))]
        out(f"\n{path.name}: «{proto.title[:80]}»")
        out(f"  МКБ-10: {', '.join(proto.icd_codes[:12]) or '—'}; фрагментов: {len(chunks)}")
        if proto.is_rehabilitation:
            out("  ПРОПУЩЕН: протокол реабилитации, клинической картины острой болезни в нём нет")
            stats["skipped"] += 1
            continue
        if not matched:
            out("  ПРОПУЩЕН: нет кейса с таким диагнозом")
            stats["skipped"] += 1
            continue
        names = ", ".join(f"{c.code} ({c.data['diagnosis']['code']})" for c in matched)
        out(f"  кейсы: {names}")
        if dry_run or not chunks:
            continue

        todo = []
        for c in matched:
            same = db.scalar(select(ScenarioChunk.id).where(
                ScenarioChunk.case_code == c.code, ScenarioChunk.source_file == path.name,
                ScenarioChunk.source_hash == digest).limit(1))
            if same and not force:
                out(f"  {c.code}: без изменений, эмбеддинги не пересчитываются")
            else:
                todo.append(c)
        if not todo:
            continue

        # Один батч эмбеддингов на файл — даже если протокол подходит нескольким кейсам
        vectors = llm.embed([f"{proto.title}. {sec}\n{text}" for _, sec, text in chunks], task="document")
        stats["embedded_chunks"] += len(chunks)
        for c in todo:
            db.execute(delete(ScenarioChunk).where(ScenarioChunk.case_code == c.code,
                                                   ScenarioChunk.source_file == path.name))
            db.add_all(
                ScenarioChunk(case_code=c.code, protocol_title=proto.title, source_file=path.name,
                              source_hash=digest, page=page, section=sec, text=text, embedding=vec.tolist())
                for (page, sec, text), vec in zip(chunks, vectors)
            )
            stats["indexed"] += 1
            out(f"  {c.code}: проиндексировано {len(chunks)} фрагментов")
        db.commit()
    scenario.index.invalidate()
    return stats


def protocol_files() -> list[Path]:
    return sorted(p for p in config.PROTOCOLS_DIR.glob("*") if p.suffix.lower() in (".pdf", ".txt"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="разобрать и показать привязку, без Gemini и записи в БД")
    ap.add_argument("--force", action="store_true", help="переиндексировать даже без изменений файла")
    args = ap.parse_args(argv)

    paths = args.paths or protocol_files()
    if not paths:
        sys.exit(f"Нет протоколов в {config.PROTOCOLS_DIR}")
    init_db()
    with SessionLocal() as db:
        stats = load(db, paths, dry_run=args.dry_run, force=args.force)
    print(f"\nИтого: {stats}")


if __name__ == "__main__":
    main()
