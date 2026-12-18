/** Data of the RoPA page (api/routes/ropa.py). */

export interface Choice {
  key: string;
  label: string;
}

export interface ActivityRow {
  id: number;
  ref: string;
  name: string;
  purpose: string;
  sensitive: "yes" | "to_check" | "no";
  abroad: string[];
  status: string;
  status_label: string;
  created: string;
  updated: string;
}

export interface Ropa {
  organisation: string;
  org_line: string;
  check_label: string;
  check_date: string;
  counts: { activities: number; active: number; sensitive: number; abroad: number };
  activities: ActivityRow[];
  choices: {
    statuses: Choice[];
    roles: Choice[];
    subjects: Choice[];
    data_categories: Choice[];
    sensitive: Choice[];
    recipients: Choice[];
    safeguards: Choice[];
    consent: Choice[];
    adequate_countries: string;
    not_adequate_help: string;
    consent_reference: string;
    fiche_help: string;
    legal_references: string;
  };
  can_edit: boolean;
}

export interface CategoryRow {
  category: string;
  description: string;
  retention: string;
}

export interface RecipientRow {
  type: string;
  detail: string;
}

export interface TransferRow {
  recipient: string;
  country: string;
  safeguard: string | null;
  note: string;
}

export interface ActivityIn {
  name: string;
  purpose: string;
  status: string;
  role: string;
  controller_name: string;
  joint_controllers: string[];
  sub_purposes: string[];
  data_subjects: string[];
  data_subjects_note: string;
  data_categories: CategoryRow[];
  sensitive: string[];
  recipients: RecipientRow[];
  recipients_note: string;
  transfers: TransferRow[];
  consent: string;
  consent_where: string;
  consent_withdraw: string;
  consent_proof: string;
  owner: string;
}

export interface ActivityOut extends ActivityIn {
  id: number;
  ref: string;
  updated: string;
  updated_by: string;
  flags: { category: string; label: string; terms: string[] }[];
  consent_gaps: string[];
  processors: { id: number; ref: string; name: string; country: string }[];
  missing_processors: string[];
  protection_need: string;
  protection_reason: string;
  measures: { text: string; note: "to_confirm" | "partly" | "" }[];
  adequacy: { country: string; status: string; label: string; note: string }[];
}

export const EMPTY_ACTIVITY: ActivityIn = {
  name: "",
  purpose: "",
  status: "draft",
  role: "controller",
  controller_name: "",
  joint_controllers: [],
  sub_purposes: [],
  data_subjects: [],
  data_subjects_note: "",
  data_categories: [],
  sensitive: [],
  recipients: [],
  recipients_note: "",
  transfers: [],
  consent: "",
  consent_where: "",
  consent_withdraw: "",
  consent_proof: "",
  owner: "",
};

export interface Saved {
  id: number;
  ref: string;
  changed: boolean;
}

export interface CheckAnswers {
  year: number;
  headcount: Record<string, number>;
  excluded: string[];
  sensitive: string;
  profiling: string;
  gdpr_art9: string;
  gdpr_occasional: string;
  gdpr_risk: string;
}

export interface Suggestion {
  status: string;
  label: string;
  reasons: { text: string; reference: string }[];
  scope: string;
}

export interface CheckPage {
  help: string;
  legal_references: string;
  threshold: number;
  headcount: { key: string; label: string; counted: boolean; basis: string; may_exclude: boolean }[];
  answers: Choice[];
  decisions: Choice[];
  gdpr_asked: boolean;
  sensitive_entries: string[];
  unreviewed: string[];
  ticked_sensitive: string[];
  hints: Record<string, string>;
  last: {
    year: number;
    decision: string;
    decision_label: string;
    collaborators: number;
    by: string;
    on: string;
    answers: CheckAnswers;
  } | null;
}

export interface CheckResult {
  collaborators: number;
  nlpd: Suggestion;
  gdpr: Suggestion;
}

export interface OrganisationPage {
  values: Record<string, string>;
  legal_forms: Choice[];
  roles: Choice[];
  role_question: string;
  role_help: string;
  languages: Choice[];
  answers: Choice[];
  cantons: string[];
  localities_source: string;
  can_edit: boolean;
}

export interface Locality {
  postcode: string;
  town: string;
  canton: string;
  label: string;
}

export interface DraftOptions {
  entries: { key: string; name: string; purpose: string; present: boolean; check_sensitive: boolean }[];
  max_description: number;
}
