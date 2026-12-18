/** Data of the Processors and transfers page (api/routes/processors.py). */
import type { Choice } from "../ropa/types";

export interface ProcessorRow {
  id: number;
  ref: string;
  name: string;
  service: string;
  stored_in: string;
  abroad: string;
  abroad_label: string;
  contract: string;
  contract_label: string;
  summary: "action" | "check" | "ok";
  summary_label: string;
}

export interface ProcessorsPage {
  organisation: string;
  role: string;
  role_label: string;
  acts_as_processor: boolean;
  intro: string;
  counts: { processors: number; without_contract: number; abroad: number; action: number };
  processors: ProcessorRow[];
  suggestions: { name: string; country: string; safeguard: string; activity_ids: number[]; activities: string[] }[];
  served: { controller: string; ref: string; activity: string; sub_processors: string[]; countries: string[] }[];
  processor_duties: string;
  disclosures: {
    level: "action" | "check" | "info";
    level_label: string;
    country: string;
    recipient: string;
    source: string;
    safeguard: string;
    note: string;
  }[];
  possibly_abroad: string[];
  adequate_countries: string;
  not_adequate_help: string;
  faq: { question: string; answer: string; source: string }[];
  legal_references: string;
  choices: {
    service_types: Choice[];
    contract: Choice[];
    sub_processors: Choice[];
    answers: Choice[];
    data_categories: Choice[];
    safeguards: Choice[];
    countries: Choice[];
    activities: Choice[];
  };
  can_edit: boolean;
}

export interface ProcessorIn {
  name: string;
  service_type: string;
  service: string;
  contact: string;
  data_categories: string[];
  data_other: string;
  secrecy: string;
  hosting_country: string;
  provider_country: string;
  access_countries: string[];
  safeguard: string;
  contract_status: string;
  contract_date: string;
  review_date: string;
  security_checked: string;
  sub_processors: string;
  activity_ids: number[];
  note: string;
}

export interface ProcessorOut extends ProcessorIn {
  id: number;
  ref: string;
  updated: string;
  updated_by: string;
  summary: "action" | "check" | "ok";
  summary_label: string;
  findings: { level: "action" | "check" | "info"; level_label: string; text: string; reference: string }[];
  dpa: {
    ref: string;
    version: number | null;
    approved_on: string;
    approved_by: string;
    waiting: boolean;
    suggest_signed: boolean;
  } | null;
  may_edit_library: boolean;
}

export const EMPTY_PROCESSOR: ProcessorIn = {
  name: "",
  service_type: "other",
  service: "",
  contact: "",
  data_categories: [],
  data_other: "",
  secrecy: "no",
  hosting_country: "Switzerland",
  provider_country: "",
  access_countries: [],
  safeguard: "",
  contract_status: "missing",
  contract_date: "",
  review_date: "",
  security_checked: "unsure",
  sub_processors: "unknown",
  activity_ids: [],
  note: "",
};
