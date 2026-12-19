import { useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { isAdmin, isStaff, useAuth } from "../auth/AuthContext";
import { LangSwitch, useI18n } from "../i18n";
import styles from "./Layout.module.css";
import ui from "./ui.module.css";

export default function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const { t } = useI18n();
  const queryClient = useQueryClient();

  const link = ({ isActive }: { isActive: boolean }) => (isActive ? `${styles.link} ${styles.active}` : styles.link);

  const onLogout = () => {
    logout();
    queryClient.clear();
  };

  return (
    <div className={styles.shell}>
      <header className={styles.header}>
        <div className={styles.inner}>
          <span className={styles.brand}>AQYLMED</span>
          <nav className={styles.nav}>
            <NavLink to="/" end className={link}>{t("Cases")}</NavLink>
            <NavLink to="/history" className={link}>{t("History")}</NavLink>
            <NavLink to="/chat" className={link}>{t("Textbook chat")}</NavLink>
            {isStaff(user) && (
              <>
                <span className={styles.divider} />
                <NavLink to="/admin/cases" className={link}>{t("Case templates")}</NavLink>
                <NavLink to="/admin/chat-logs" className={link}>{t("Chat logs")}</NavLink>
              </>
            )}
            {isAdmin(user) && <NavLink to="/admin/textbooks" className={link}>{t("Textbooks")}</NavLink>}
          </nav>
          <div className={styles.user}>
            <LangSwitch />
            <span>
              {user?.first_name} {user?.last_name}
            </span>
            <span className={ui.badge}>{user?.role && t(user.role)}</span>
            <button className={`${ui.ghost} ${ui.small}`} onClick={onLogout}>
              {t("Log out")}
            </button>
          </div>
        </div>
      </header>
      <main className={styles.main}>{children}</main>
    </div>
  );
}
