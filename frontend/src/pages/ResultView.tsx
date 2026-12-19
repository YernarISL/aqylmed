import { Link } from "react-router-dom";
import type { AttemptDetail, Citation, Verdict } from "../api/types";
import CitationView from "../components/CitationView";
import { formatDate } from "../format";
import { useI18n } from "../i18n";
import ui from "../components/ui.module.css";
import EventLog from "./EventLog";
import styles from "./ResultView.module.css";

const VERDICT_CLASS: Record<Verdict, string> = { correct: ui.ok, related: ui.warn, incorrect: ui.bad };

function Reference({ reference }: { reference: Citation | null }) {
  const { t } = useI18n();
  return reference ? <CitationView citation={reference} /> : <p className={ui.muted}>{t("No textbook reference found.")}</p>;
}

/** US-07 score + US-08 feedback for a submitted attempt. */
export default function ResultView({ attempt }: { attempt: AttemptDetail }) {
  const { t, lang } = useI18n();
  const r = attempt.result!;
  const dxName = (d: { name: string | null; name_ru?: string | null }) =>
    lang === "ru" ? (d.name_ru ?? d.name) : d.name;
  const labels = Object.fromEntries(
    [...r.history.asked, ...r.history.missed].map((q) => [q.id, q.label]),
  );
  const parts = [
    { key: "history", name: t("History taking") },
    { key: "tests", name: t("Examinations") },
    { key: "diagnosis", name: t("Diagnosis") },
  ] as const;

  return (
    <>
      <div className={ui.pageHeader}>
        <div>
          <h1>{attempt.case.title}</h1>
          <span className={ui.muted}>
            {attempt.patient.name}, {attempt.patient.age} · {t(attempt.case.specialty)} · {t("submitted")}{" "}
            {attempt.submitted_at && formatDate(attempt.submitted_at)}
          </span>
        </div>
        <Link to="/" className={ui.linkButton}>
          {t("Back to cases")}
        </Link>
      </div>

      <div className={styles.top}>
        <section className={`${ui.card} ${styles.score}`}>
          <div className={styles.total}>
            {r.score}
            <span>/100</span>
          </div>
          <span className={`${ui.badge} ${VERDICT_CLASS[r.diagnosis.verdict]}`}>{t(r.label)}</span>
          <div className={styles.bars}>
            {parts.map((p) => (
              <div key={p.key}>
                <div className={styles.barLabel}>
                  <span>{p.name}</span>
                  <span className="mono">
                    {r.parts[p.key]} / {r.max_parts[p.key]}
                  </span>
                </div>
                <div className={styles.bar}>
                  <div style={{ width: `${(100 * r.parts[p.key]) / r.max_parts[p.key]}%` }} />
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className={ui.card}>
          <h2>{t("Diagnosis")}</h2>
          <dl className={styles.diag}>
            <dt>{t("Your answer")}</dt>
            <dd>
              <span className="mono">{r.diagnosis.submitted.code}</span> {dxName(r.diagnosis.submitted)}
            </dd>
            <dt>{t("Correct")}</dt>
            <dd>
              <span className="mono">{r.diagnosis.correct.code}</span> {dxName(r.diagnosis.correct)}
            </dd>
            {r.diagnosis.differential.length > 0 && (
              <>
                <dt>{t("Differential")}</dt>
                <dd>{r.diagnosis.differential.join(", ")}</dd>
              </>
            )}
          </dl>
        </section>
      </div>

      <div className={styles.columns}>
        <section className={ui.card}>
          <h2>{t("History taking")}</h2>
          <p className={ui.muted}>
            {t("{a} of {b} key categories covered · {q} questions asked", {
              a: r.history.asked.length,
              b: r.history.asked.length + r.history.missed.length,
              q: r.history.questions_total,
            })}
          </p>
          <div className={styles.tagList}>
            {r.history.asked.map((q) => (
              <span key={q.id} className={`${ui.badge} ${ui.ok}`}>
                {q.label}
              </span>
            ))}
          </div>
          {r.history.missed.length > 0 && <h3 className={styles.missedTitle}>{t("Missed")}</h3>}
          <div className={ui.stack}>
            {r.history.missed.map((q) => (
              <div key={q.id} className={styles.missed}>
                <span className={`${ui.badge} ${ui.bad}`}>{q.label}</span>
                <Reference reference={q.reference} />
              </div>
            ))}
          </div>
        </section>

        <section className={ui.card}>
          <h2>{t("Examinations")}</h2>
          <p className={ui.muted}>
            {t("{n} ordered · {k} of {m} key tests", {
              n: r.tests.ordered.length,
              k: r.tests.key_ordered.length,
              m: r.tests.key_ordered.length + r.tests.missed.length,
            })}
          </p>
          <div className={styles.tagList}>
            {r.tests.ordered.map((x) => (
              <span key={x} className={`${ui.badge} ${r.tests.key_ordered.includes(x) ? ui.ok : ""}`}>
                {t(x)}
              </span>
            ))}
          </div>
          {r.tests.missed.length > 0 && <h3 className={styles.missedTitle}>{t("Missed key tests")}</h3>}
          <div className={ui.stack}>
            {r.tests.missed.map((x) => (
              <div key={x.name} className={styles.missed}>
                <span className={`${ui.badge} ${ui.bad}`}>{t(x.name)}</span>
                <Reference reference={x.reference} />
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className={`${ui.card} ${styles.log}`}>
        <h2>{t("Case log")}</h2>
        <p className={ui.muted}>{t("Each question is tagged with the key history category it covered.")}</p>
        <EventLog events={attempt.events} labels={labels} />
      </section>
    </>
  );
}
