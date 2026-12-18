import { Autocomplete, TagsInput } from "@mantine/core";

import type { Choice } from "../pages/ropa/types";

/**
 * Countries are stored in English (key) and shown in the user's language (label). A country
 * that is not in the list can be typed; it is kept as typed.
 */
const toLabel = (choices: Choice[], key: string) => choices.find((c) => c.key === key)?.label ?? key;
const toKey = (choices: Choice[], label: string) =>
  choices.find((c) => c.label.toLowerCase() === label.trim().toLowerCase())?.key ?? label.trim();

export function CountryInput({
  choices,
  value,
  onChange,
  ...props
}: {
  choices: Choice[];
  value: string;
  onChange: (key: string) => void;
  label: string;
  description?: string;
  placeholder?: string;
  disabled?: boolean;
}) {
  return (
    <Autocomplete
      {...props}
      data={choices.map((c) => c.label)}
      value={toLabel(choices, value)}
      onChange={(label) => onChange(toKey(choices, label))}
      maxLength={100}
    />
  );
}

export function CountriesInput({
  choices,
  value,
  onChange,
  ...props
}: {
  choices: Choice[];
  value: string[];
  onChange: (keys: string[]) => void;
  label: string;
  description?: string;
  placeholder?: string;
  disabled?: boolean;
}) {
  return (
    <TagsInput
      {...props}
      data={choices.map((c) => c.label)}
      value={value.map((key) => toLabel(choices, key))}
      onChange={(labels) => onChange(labels.map((label) => toKey(choices, label)))}
      maxTags={50}
    />
  );
}
