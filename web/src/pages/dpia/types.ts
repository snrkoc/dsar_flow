/** Shapes of the DPIA API (api/routes/dpia.py). */
import type { Choice } from "../ropa/types";

export interface OverviewLine {
  activity_id: number;
  ref: string;
  name: string;
  draft_in_ropa: boolean;
  state: string;
  state_label: string;
  sentence: string;
  action: string;
  target: "check" | "dpia";
  dpia_id: number | null;
}

export interface Tile {
  key: string;
  title: string;
  count: number;
  state: "open" | "partly" | "done";
  members: string[];
}

export interface AssessmentRow {
  id: number;
  ref: string;
  title: string;
  version: number;
  status: string;
  status_label: string;
  result: string;
  result_label: string;
}

export interface DpiaPage {
  organisation: string;
  intro: string;
  score: number;
  in_order: number;
  total: number;
  next_steps: OverviewLine[];
  serious_gap: string;
  tiles: Tile[];
  lines: OverviewLine[];
  assessments: AssessmentRow[];
  activities: Choice[];
  faq: { question: string; answer: string; source: string }[];
  can_edit: boolean;
}

export interface Question {
  key: string;
  text: string;
  help: string;
  reference: string;
  suggested: string;
  source: string;
}

export interface CheckView {
  absolute: Question[];
  notable: Question[];
  overall: Question;
  exemptions: Question[];
  show_exemptions: boolean;
  hints: string[];
  answers: Record<string, string>;
  result: string;
  result_label: string;
  reasons: { text: string; reference: string }[];
  gdpr_note: string;
  answer_choices: Choice[];
  signer: string;
}

export interface Field {
  key: string;
  label: string;
  required: boolean;
  value: string;
}

export interface Section {
  key: string;
  title: string;
  fields: Field[];
  missing: number;
}

export interface Risk {
  id: number;
  number: number;
  risk_key: string;
  title: string;
  example: string;
  likelihood: number | null;
  severity: number | null;
  res_likelihood: number | null;
  res_severity: number | null;
  before: string;
  before_label: string;
  after: string;
  after_label: string;
  measures: string[];
  measure_rows: { key: string; text: string; status_label: string; in_place: boolean }[];
  weak: number;
  suggested_measures: string[];
  other_measures: string;
  cannot_influence: boolean;
  note: string;
}

export interface Cell {
  severity: number;
  likelihood: number;
  level: string;
  before: number[];
  after: number[];
}

export interface Duty {
  key: string;
  text: string;
  reference: string;
  sent: string;
  due: string;
}

export interface Consultation {
  required: boolean;
  has_adviser: boolean;
  gdpr: boolean;
  adviser_hint: boolean;
  adviser_help: string;
  duties: Duty[];
  adviser_consulted: boolean;
  adviser_date: string;
  fdpic_sent: string;
  fdpic_extended: boolean;
  fdpic_answer: string;
  eu_sent: string;
  eu_extended: boolean;
}

export interface Assessment {
  id: number;
  ref: string;
  title: string;
  version: number;
  status: string;
  status_label: string;
  locked: boolean;
  activities: string[];
  changed_activities: string[];
  result: string;
  result_label: string;
  advice: { level: "info" | "done" | "high"; title: string; text: string; reference: string; appoint: string };
  percent: number;
  done: number;
  total: number;
  missing: string[];
  warnings: string[];
  sections: Section[];
  principles: { key: string; text: string; reference: string; value: string }[];
  risks: Risk[];
  matrix: Cell[];
  consultation: Consultation;
  approved_by: string;
  approved_on: string;
  acceptable_label: string;
  decision_reason: string;
  review_date: string;
  ended_at: string;
  keep_until: string;
  versions: { version: number; approved_by: string; approved_at: string; result_label: string }[];
  can_delete: boolean;
  delete_note: string;
  signer: string;
  choices: {
    likelihood: Choice[];
    severity: Choice[];
    severity_help: string;
    levels: Choice[];
    principle_answers: Choice[];
    acceptable: Choice[];
    measures: Choice[];
    areas: Choice[];
    risks: Choice[];
  };
  can_edit: boolean;
  may_edit: boolean;
}
