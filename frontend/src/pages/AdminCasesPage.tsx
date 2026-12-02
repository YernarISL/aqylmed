import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { adminListCases, generateCase, publishCase, unpublishCase } from "../api/endpoints";
import { errorMessage } from "../api/errors";
import type { AdminCase, Difficulty, GenerateCaseRequest } from "../api/types";
import ui from "../components/ui.module.css";
import { useI18n } from "../i18n";
import styles from "./AdminCasesPage.module.css";

export default function AdminCasesPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { t } = useI18n();
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);

  const cases = useQuery({ queryKey: ["adminCases", status], queryFn: () => adminListCases(status || undefined) });

  const toggle = async (c: AdminCase) => {
    setBusyId(c.id);
    setError("");
    try {
      await (c.status === "published" ? unpublishCase(c.id) : publishCase(c.id));
      queryClient.invalidateQueries({ queryKey: ["adminCases"] });
      queryClient.invalidateQueries({ queryKey: ["cases"] });
      queryClient.invalidateQueries({ queryKey: ["specialties"] });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <>
      <div className={ui.pageHeader}>
        <h1>{t("Case templates")}</h1>
        <div className={ui.row}>
          <select value={status} onChange={(e) => setStatus(e.target.value)} className={styles.filter}>
            <option value="">{t("All statuses")}</option>
            <option value="published">{t("Published")}</option>
            <option value="draft">{t("Draft")}</option>
          </select>
          <Link to="/admin/cases/new" className={ui.linkButton}>
            {t("New case")}
          </Link>
        </div>
      </div>

      <GenerateForm onCreated={(id) => navigate(`/admin/cases/${id}`)} />

      {error && <p className={ui.error}>{error}</p>}
      {cases.error && <p className={ui.error}>{errorMessage(cases.error)}</p>}

      <div className={ui.card}>
        <table>
          <thead>
            <tr>
              <th>{t("Code")}</th>
              <th>{t("Title")}</th>
              <th>{t("Specialty")}</th>
              <th>{t("Difficulty")}</th>
              <th>{t("Diagnosis")}</th>
              <th>{t("Status")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {cases.data?.map((c) => (
              <tr key={c.id}>
                <td className="mono">{c.code}</td>
                <td>{c.title}</td>
                <td>{t(c.specialty)}</td>
                <td>{t(c.difficulty)}</td>
                <td>
                  <span className="mono">{c.diagnosis.code}</span> {c.diagnosis.name}
                </td>
                <td>
                  <span className={`${ui.badge} ${c.status === "published" ? ui.ok : ""}`}>{t(c.status)}</span>
                </td>
                <td>
                  <div className={styles.actions}>
                    <Link to={`/admin/cases/${c.id}`}>{t("Edit")}</Link>
                    <button className={`${ui.ghost} ${ui.small}`} disabled={busyId === c.id} onClick={() => toggle(c)}>
                      {c.status === "published" ? t("Unpublish") : t("Publish")}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {cases.data?.length === 0 && <p className={ui.muted}>{t("No cases.")}</p>}
      </div>
    </>
  );
}

function GenerateForm({ onCreated }: { onCreated: (id: number) => void }) {
  const { t } = useI18n();
  const [form, setForm] = useState<Required<GenerateCaseRequest>>({
    disease: "",
    specialty: "Internal Medicine",
    difficulty: "easy",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const created = await generateCase(form);
      onCreated(created.id);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <form className={`${ui.card} ${styles.generate}`} onSubmit={submit}>
      <h2>{t("Generate a draft with AI")}</h2>
      <p className={ui.muted}>{t("The model writes a draft only. Review it before publishing to students.")}</p>
      <div className={styles.genRow}>
        <label>
          {t("Disease")}
          <input
            required
            minLength={3}
            placeholder={t("e.g. Community-acquired pneumonia")}
            value={form.disease}
            onChange={(e) => setForm({ ...form, disease: e.target.value })}
          />
        </label>
        <label>
          {t("Specialty")}
          <input value={form.specialty} onChange={(e) => setForm({ ...form, specialty: e.target.value })} />
        </label>
        <label>
          {t("Difficulty")}
          <select
            value={form.difficulty}
            onChange={(e) => setForm({ ...form, difficulty: e.target.value as Difficulty })}
          >
            <option value="easy">{t("Easy")}</option>
            <option value="medium">{t("Medium")}</option>
            <option value="hard">{t("Hard")}</option>
          </select>
        </label>
        <button disabled={busy}>{busy ? t("Generating…") : t("Generate")}</button>
      </div>
      {error && <p className={ui.error}>{error}</p>}
    </form>
  );
}
