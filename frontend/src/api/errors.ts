import { isAxiosError } from "axios";
import { translate } from "../i18n";

interface ValidationItem {
  loc?: (string | number)[];
  msg: string;
}

/** Turns a FastAPI error (detail as a string, an object with message, or a 422 list) into readable text
 *  in the UI language (known backend messages are translated, unknown ones are shown as is). */
export const errorMessage = (err: unknown): string => {
  if (!isAxiosError(err)) return err instanceof Error ? err.message : translate("Something went wrong");
  const detail = err.response?.data?.detail;
  if (!detail)
    return err.response
      ? translate("Request failed ({status})", { status: err.response.status })
      : translate("Server is unreachable");
  if (typeof detail === "string") return translate(detail);
  if (Array.isArray(detail)) {
    return (detail as ValidationItem[])
      .map((d) => {
        const where = (d.loc ?? []).filter((p) => p !== "body").join(".");
        const msg = translate(d.msg.replace(/^Value error, /, ""));
        return where ? `${where}: ${msg}` : msg;
      })
      .join("\n");
  }
  if (typeof detail === "object" && "message" in detail) return translate(String(detail.message));
  return JSON.stringify(detail);
};

export const errorStatus = (err: unknown): number | undefined =>
  isAxiosError(err) ? err.response?.status : undefined;
