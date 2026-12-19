import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { abandonAttempt, askPatient, getAttempt, getTests, orderTest, searchIcd, submitAttempt } from "../api/endpoints";
import { errorMessage } from "../api/errors";
import type { AttemptDetail, IcdItem } from "../api/types";
import ui from "../components/ui.module.css";
import { useI18n } from "../i18n";
import styles from "./AttemptPage.module.css";
import EventLog from "./EventLog";
import ResultView from "./ResultView";

export default function AttemptPage() {
  const { t } = useI18n();
  const id = Number(useParams().id);
  const attempt = useQuery({ queryKey: ["attempt", id], queryFn: () => getAttempt(id) });

  if (attempt.isLoading) return <p className={ui.muted}>{t("Loading…")}</p>;
  if (attempt.error) return <p className={ui.error}>{errorMessage(attempt.error)}</p>;
  const a = attempt.data!;

  if (a.status === "submitted") return <ResultView attempt={a} />;
  if (a.status === "abandoned")
    return (
      <div className={ui.card}>
        <h1>{a.case.title}</h1>
        <p className={ui.muted}>{t("This attempt was abandoned and can no longer be continued.")}</p>
        <Link to="/">{t("Back to cases")}</Link>
      </div>
    );
  return <ActiveAttempt a={a} />;
}

// ------------------------------------------------------------------ active attempt

function ActiveAttempt({ a }: { a: AttemptDetail }) {
  const { t } = useI18n();
  const id = a.attempt_id;
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const tests = useQuery({ queryKey: ["tests"], queryFn: getTests });

  const [question, setQuestion] = useState("");
  const [pendingQuestion, setPendingQuestion] = useState("");
  const [orderingTest, setOrderingTest] = useState("");
  const [error, setError] = useState("");
  const logEnd = useRef<HTMLDivElement>(null);

  const ordered = new Set(a.events.filter((e) => e.kind === "test").map((e) => e.test_name));
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["attempt", id] });

  useEffect(() => {
    logEnd.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [a.events.length, pendingQuestion]);

  const ask = async (e: FormEvent) => {
    e.preventDefault();
    const text = question.trim();
    if (!text) return setError(t("Type a question"));
    setError("");
    setPendingQuestion(text);
    setQuestion("");
    try {
      await askPatient(id, text);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
      setQuestion(text);
    } finally {
      setPendingQuestion("");
    }
  };

  const order = async (name: string) => {
    setOrderingTest(name);
    setError("");
    try {
      await orderTest(id, name);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setOrderingTest("");
    }
  };

  const abandon = async () => {
    if (!window.confirm(t("Abandon this case? Your progress will be lost."))) return;
    try {
      await abandonAttempt(id);
      queryClient.invalidateQueries({ queryKey: ["activeAttempt"] });
      navigate("/");
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const v = a.vitals;

  return (
    <>
      <div className={ui.pageHeader}>
        <div>
          <h1>{a.case.title}</h1>
          <span className={ui.muted}>
            {t(a.case.specialty)} · {a.case.code}
          </span>
        </div>
        <button className={ui.danger} onClick={abandon}>
          {t("Abandon case")}
        </button>
      </div>

      <div className={styles.layout}>
        {/* ---------- patient ---------- */}
        <aside className={`${ui.card} ${styles.patient}`}>
          <h2>{a.patient.name}</h2>
          <p className={ui.muted}>
            {a.patient.sex === "male" ? t("Male") : t("Female")}, {a.patient.age} {t("y.o.")}
            {a.patient.occupation && ` · ${a.patient.occupation}`}
          </p>
          <h3 className={styles.sectionTitle}>{t("Vital signs")}</h3>
          <dl className={styles.vitals}>
            <dt>{t("Temperature")}</dt>
            <dd>{v.temperature_c} °C</dd>
            <dt>{t("Heart rate")}</dt>
            <dd>{v.heart_rate_bpm} {t("bpm")}</dd>
            <dt>{t("Blood pressure")}</dt>
            <dd>{v.blood_pressure} {t("mmHg")}</dd>
            <dt>{t("Resp. rate")}</dt>
            <dd>{v.resp_rate} {t("/min")}</dd>
            <dt>SpO₂</dt>
            <dd>{v.spo2_pct} %</dd>
          </dl>
        </aside>

        {/* ---------- interview ---------- */}
        <section className={`${ui.card} ${styles.chat}`}>
          <h3 className={styles.sectionTitle}>{t("Interview")}</h3>
          <div className={styles.log}>
            <EventLog events={a.events} />
            {pendingQuestion && (
              <>
                <EventLog events={[{ id: -1, kind: "question", content: pendingQuestion, created_at: "" }]} />
                <p className={ui.muted}>{t("Patient is answering…")}</p>
              </>
            )}
            <div ref={logEnd} />
          </div>
          {error && <p className={ui.error}>{error}</p>}
          <form className={styles.ask} onSubmit={ask}>
            <input
              placeholder={t("Ask the patient a question…")}
              maxLength={1000}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              disabled={!!pendingQuestion}
            />
            <button disabled={!!pendingQuestion}>{t("Ask")}</button>
          </form>
        </section>

        {/* ---------- tests ---------- */}
        <aside className={`${ui.card} ${styles.tests}`}>
          <h3 className={styles.sectionTitle}>{t("Examinations & tests")}</h3>
          {tests.data &&
            Object.entries(tests.data).map(([group, names]) => (
              <div key={group} className={styles.testGroup}>
                <div className={styles.groupName}>{t(group)}</div>
                {names.map((name) => (
                  <button
                    key={name}
                    className={ordered.has(name) ? styles.testDone : styles.test}
                    disabled={ordered.has(name) || !!orderingTest}
                    onClick={() => order(name)}
                  >
                    {t(name)}
                    {orderingTest === name && " …"}
                    {ordered.has(name) && <span className={styles.check}>{t("ordered")}</span>}
                  </button>
                ))}
              </div>
            ))}
        </aside>
      </div>

      <DiagnosisForm attemptId={id} />
    </>
  );
}

// ------------------------------------------------------------------ diagnosis (US-04)

/** ICD-10 name in the UI language, the other language as a small hint. */
function IcdName({ item }: { item: { name: string; name_ru?: string | null } }) {
  const { lang } = useI18n();
  const ru = item.name_ru && item.name_ru !== item.name ? item.name_ru : null;
  if (!ru) return <>{item.name}</>;
  const [main, alt] = lang === "ru" ? [ru, item.name] : [item.name, ru];
  return (
    <>
      {main} <span className={styles.icdAlt}>{alt}</span>
    </>
  );
}

function DiagnosisForm({ attemptId }: { attemptId: number }) {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const [debounced, setDebounced] = useState("");
  const [selected, setSelected] = useState<IcdItem | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const t = setTimeout(() => setDebounced(text.trim()), 250);
    return () => clearTimeout(t);
  }, [text]);

  const results = useQuery({
    queryKey: ["icd", debounced],
    queryFn: () => searchIcd(debounced),
    enabled: debounced.length > 0 && !selected,
  });

  const submit = async () => {
    if (!selected) return;
    const name = lang === "ru" ? (selected.name_ru ?? selected.name) : selected.name;
    if (!window.confirm(t("Submit final diagnosis {code} — {name}? The case becomes read-only.", { code: selected.code, name })))
      return;
    setBusy(true);
    setError("");
    try {
      await submitAttempt(attemptId, selected.code);
      queryClient.invalidateQueries({ queryKey: ["attempt", attemptId] });
      queryClient.invalidateQueries({ queryKey: ["history"] });
      queryClient.invalidateQueries({ queryKey: ["activeAttempt"] });
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <section className={`${ui.card} ${styles.diagnosis}`}>
      <h3 className={styles.sectionTitle}>{t("Final diagnosis (ICD-10)")}</h3>
      <div className={styles.diagRow}>
        <div className={styles.picker}>
          {selected ? (
            <div className={styles.selected}>
              <span className="mono">{selected.code}</span> <IcdName item={selected} />
              <button className={`${ui.ghost} ${ui.small}`} onClick={() => setSelected(null)}>
                {t("Change")}
              </button>
            </div>
          ) : (
            <input
              placeholder={t("Search by code or name, e.g. I21, infarction or инфаркт")}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          )}
          {!selected && results.data && results.data.length > 0 && (
            <ul className={styles.icdList}>
              {results.data.map((i) => (
                <li key={i.code}>
                  <button onClick={() => setSelected(i)}>
                    <span className="mono">{i.code}</span> <IcdName item={i} />
                  </button>
                </li>
              ))}
            </ul>
          )}
          {!selected && results.data?.length === 0 && <p className={ui.muted}>{t("No matching codes.")}</p>}
        </div>
        <button onClick={submit} disabled={!selected || busy}>
          {busy ? t("Submitting…") : t("Submit diagnosis")}
        </button>
      </div>
      {error && <p className={ui.error}>{error}</p>}
    </section>
  );
}
