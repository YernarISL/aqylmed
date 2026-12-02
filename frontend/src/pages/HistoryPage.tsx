import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { getHistory } from "../api/endpoints";
import { errorMessage } from "../api/errors";
import { formatDate } from "../format";
import ui from "../components/ui.module.css";
import { useI18n } from "../i18n";

const scoreClass = (score: number) => (score >= 70 ? ui.ok : score >= 40 ? ui.warn : ui.bad);

export default function HistoryPage() {
  const { t } = useI18n();
  const history = useQuery({ queryKey: ["history"], queryFn: getHistory });

  return (
    <>
      <div className={ui.pageHeader}>
        <h1>{t("My attempts")}</h1>
      </div>
      {history.error && <p className={ui.error}>{errorMessage(history.error)}</p>}
      {history.data?.length === 0 && (
        <p className={ui.muted}>
          {t("No completed cases yet.")} <Link to="/">{t("Pick a case")}</Link> {t("to get started.")}
        </p>
      )}
      {!!history.data?.length && (
        <div className={ui.card}>
          <table>
            <thead>
              <tr>
                <th>{t("Date")}</th>
                <th>{t("Case")}</th>
                <th>{t("Specialty")}</th>
                <th>{t("Score")}</th>
                <th>{t("Result")}</th>
              </tr>
            </thead>
            <tbody>
              {history.data.map((h) => (
                <tr key={h.attempt_id}>
                  <td className={ui.muted}>{formatDate(h.date)}</td>
                  <td>
                    <Link to={`/attempt/${h.attempt_id}`}>{h.case.title}</Link>
                  </td>
                  <td>{t(h.case.specialty)}</td>
                  <td>
                    <span className={`${ui.badge} ${scoreClass(h.score)}`}>{h.score} / 100</span>
                  </td>
                  <td>{h.label && t(h.label)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
