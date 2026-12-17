/**
 * Names of the menu sections and pages (url paths as in the Python menu.py / access.py).
 * Section names have their own ids ("menu.records"): as menu headings their French differs
 * from the same English word elsewhere (Python: pgettext("menu", ...)).
 */
import { i18n } from "./i18n";

export function sectionTitle(key: string): string {
  switch (key) {
    case "overview":
      return i18n._({ id: "menu.overview", message: "Overview" });
    case "records":
      return i18n._({ id: "menu.records", message: "Records" });
    case "documents":
      return i18n._({ id: "menu.documents", message: "Documents" });
    case "events":
      return i18n._({ id: "menu.events", message: "Requests and incidents" });
    case "security":
      return i18n._({ id: "menu.security", message: "Security" });
    default:
      return key;
  }
}

export function pageTitle(page: string): string {
  switch (page) {
    case "home":
      return i18n._("Home");
    case "dashboard":
      return i18n._("Dashboard");
    case "data-flow":
      return i18n._("Data flow map");
    case "wizard":
      return i18n._("Setup wizard");
    case "gap-analysis":
      return i18n._("Gap analysis");
    case "ropa":
      return i18n._("RoPA");
    case "processors":
      return i18n._("Processors and transfers");
    case "dpia":
      return i18n._("DPIA");
    case "privacy-notices":
      return i18n._("Privacy notices");
    case "consent-forms":
      return i18n._("Consent forms");
    case "documents":
      return i18n._("Document library");
    case "requests":
      return i18n._("Requests");
    case "incidents":
      return i18n._("Incidents");
    case "security":
      return i18n._("Security measures");
    case "members":
      return i18n._("Members");
    case "account":
      return i18n._("My account");
    case "report-request":
      return i18n._("Pass on a request");
    case "platform":
      return i18n._("Platform");
    case "dpo-inbox":
      return i18n._("DPO inbox");
    default:
      return page;
  }
}

/** The order of the sections in the top menu (menu.py SECTIONS). */
export const SECTION_ORDER = ["overview", "records", "documents", "events", "security"];
