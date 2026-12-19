import { useState, type ChangeEvent, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { errorMessage } from "../api/errors";
import type { RegisterRequest } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import ui from "../components/ui.module.css";
import { LangSwitch, useI18n } from "../i18n";
import styles from "./AuthPage.module.css";

export default function RegisterPage() {
  const { user, register } = useAuth();
  const { t } = useI18n();
  const navigate = useNavigate();
  const [form, setForm] = useState<RegisterRequest>({
    email: "",
    password: "",
    first_name: "",
    last_name: "",
    university: "",
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const set = (key: keyof RegisterRequest) => (e: ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [key]: e.target.value });

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await register(form);
      navigate("/");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={styles.wrap}>
      <div className={`${ui.card} ${styles.box}`}>
        <div className={styles.brand}>AQYLMED</div>
        <LangSwitch />
        <h1>{t("Create a student account")}</h1>
        <form className={styles.form} onSubmit={onSubmit}>
          <div className={styles.two}>
            <label>
              {t("First name")}
              <input required value={form.first_name} onChange={set("first_name")} />
            </label>
            <label>
              {t("Last name")}
              <input value={form.last_name} onChange={set("last_name")} />
            </label>
          </div>
          <label>
            {t("University")}
            <input value={form.university} onChange={set("university")} />
          </label>
          <label>
            {t("Email")}
            <input type="email" required value={form.email} onChange={set("email")} />
          </label>
          <label>
            {t("Password (min. 8 characters)")}
            <input type="password" required minLength={8} value={form.password} onChange={set("password")} />
          </label>
          {error && <div className={ui.error}>{error}</div>}
          <button disabled={busy}>{busy ? t("Creating…") : t("Create account")}</button>
        </form>
        <div className={styles.footer}>
          {t("Already registered?")} <Link to="/login">{t("Sign in")}</Link>
        </div>
      </div>
    </div>
  );
}
