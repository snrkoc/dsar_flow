/** One risk in a pop-up: rate it before and after the measures and link the measures (sections 4 to 6). */
import {
  Button,
  Checkbox,
  Group,
  Modal,
  MultiSelect,
  Select,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  TextInput,
} from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../../api";
import { Feedback } from "../../components/Feedback";
import { COLORS } from "../../theme";
import type { Choice } from "../ropa/types";
import type { Assessment, Risk } from "./types";

function Rating({
  label,
  choices,
  value,
  onChange,
  description,
}: {
  label: string;
  choices: Choice[];
  value: number | null;
  onChange: (value: number | null) => void;
  description?: string;
}) {
  const { i18n } = useLingui();
  return (
    <Select
      label={label}
      description={description}
      data={[{ value: "0", label: i18n._("Not rated") }, ...choices.map((c) => ({ value: c.key, label: c.label }))]}
      value={String(value ?? 0)}
      onChange={(picked) => onChange(picked && picked !== "0" ? Number(picked) : null)}
      allowDeselect={false}
    />
  );
}

export function RiskEditor({
  base,
  item,
  risk,
  onClose,
  onSaved,
}: {
  base: string;
  item: Assessment;
  risk: Risk;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const { i18n } = useLingui();
  const [form, setForm] = useState({
    title: risk.title,
    likelihood: risk.likelihood,
    severity: risk.severity,
    measures: risk.measures,
    other_measures: risk.other_measures,
    res_likelihood: risk.res_likelihood,
    res_severity: risk.res_severity,
    cannot_influence: risk.cannot_influence,
    note: risk.note,
  });
  const [plan, setPlan] = useState({ title: "", area: item.choices.areas[0]?.key ?? "", owner: "", due: "" });
  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) =>
    setForm((before) => ({ ...before, [key]: value }));
  const url = `${base}/${item.id}/risks/${risk.id}`;
  const save = useMutation({
    mutationFn: () => api.put(url, form),
    onSuccess: () => onSaved(i18n._("Risk saved.")),
  });
  const planned = useMutation({
    mutationFn: () => api.post<{ key: string }>(`${url}/plan`, plan),
    onSuccess: (made) =>
      onSaved(i18n._("{key} added to Security (answer No, planned) and linked to the risk.", { key: made.key })),
  });
  const remove = useMutation({
    mutationFn: () => api.delete(url),
    onSuccess: () => onSaved(i18n._("Risk removed.")),
  });
  const choices = item.choices;
  const suggested = risk.suggested_measures.join(", ") || i18n._("none");
  return (
    <Modal opened onClose={onClose} size="lg" title={<Text fw={700}>{i18n._("Risk")}</Text>}>
      <Stack gap={12} data-testid="risk-editor">
        {risk.example && (
          <Text fz={13} c={COLORS.muted}>
            {i18n._("Example: {example}", { example: risk.example })}
          </Text>
        )}
        <TextInput
          label={i18n._("Risk")}
          value={form.title}
          onChange={(event) => set("title", event.currentTarget.value)}
        />
        <Text fw={600}>{i18n._("4. Before the measures")}</Text>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <Rating
            label={i18n._("Likelihood")}
            choices={choices.likelihood}
            value={form.likelihood}
            onChange={(v) => set("likelihood", v)}
          />
          <Rating
            label={i18n._("Severity for the people concerned")}
            choices={choices.severity}
            value={form.severity}
            onChange={(v) => set("severity", v)}
          />
        </SimpleGrid>
        <Text fz={12} c={COLORS.muted}>
          {choices.severity_help}
        </Text>
        <Text fw={600}>{i18n._("5. Measures")}</Text>
        <MultiSelect
          label={i18n._("Security measures that reduce this risk")}
          description={i18n._(
            "Suggested for this risk: {measures}. A measure counts fully only when Security shows it as In place.",
            { measures: suggested },
          )}
          data={choices.measures.map((c) => ({ value: c.key, label: c.label }))}
          value={form.measures}
          onChange={(value) => set("measures", value)}
          searchable
        />
        <Textarea
          label={i18n._("Other measures (legal, organisational)")}
          placeholder={i18n._("e.g. data processing agreement with standard contractual clauses; staff instruction")}
          autosize
          minRows={2}
          value={form.other_measures}
          onChange={(event) => set("other_measures", event.currentTarget.value)}
        />
        <Text fw={600}>{i18n._("6. After the measures")}</Text>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <Rating
            label={i18n._("Likelihood after")}
            choices={choices.likelihood}
            value={form.res_likelihood}
            onChange={(v) => set("res_likelihood", v)}
          />
          <Rating
            label={i18n._("Severity after")}
            choices={choices.severity}
            value={form.res_severity}
            onChange={(v) => set("res_severity", v)}
          />
        </SimpleGrid>
        <Checkbox
          label={i18n._("We cannot influence this risk (e.g. access by a foreign authority)")}
          checked={form.cannot_influence}
          onChange={(event) => set("cannot_influence", event.currentTarget.checked)}
        />
        <Textarea
          label={i18n._("Note (optional)")}
          autosize
          minRows={2}
          value={form.note}
          onChange={(event) => set("note", event.currentTarget.value)}
        />
        <Group justify="space-between">
          <Button onClick={() => save.mutate()} loading={save.isPending}>
            {i18n._("Save")}
          </Button>
          <Button variant="subtle" color="red" onClick={() => remove.mutate()} loading={remove.isPending}>
            {i18n._("Remove this risk")}
          </Button>
        </Group>
        <Feedback error={save.error ?? remove.error} />
        <div style={{ borderTop: `1px solid ${COLORS.border}`, paddingTop: 12 }}>
          <Text fw={600} mb={6}>
            {i18n._("Plan a new security measure for this risk")}
          </Text>
          <TextInput
            label={i18n._("Measure")}
            placeholder={i18n._("e.g. encrypt the beneficiary folder")}
            value={plan.title}
            onChange={(event) => setPlan({ ...plan, title: event.currentTarget.value })}
          />
          <SimpleGrid cols={{ base: 1, sm: 3 }} mt={8}>
            <Select
              label={i18n._("Area")}
              data={choices.areas.map((c) => ({ value: c.key, label: c.label }))}
              value={plan.area}
              onChange={(value) => setPlan({ ...plan, area: value ?? "" })}
              allowDeselect={false}
            />
            <TextInput
              label={i18n._("Who is responsible?")}
              value={plan.owner}
              onChange={(event) => setPlan({ ...plan, owner: event.currentTarget.value })}
            />
            <TextInput
              type="date"
              label={i18n._("Due")}
              value={plan.due}
              onChange={(event) => setPlan({ ...plan, due: event.currentTarget.value })}
            />
          </SimpleGrid>
          <Button
            mt={10}
            size="xs"
            variant="default"
            disabled={!plan.title.trim()}
            onClick={() => planned.mutate()}
            loading={planned.isPending}
          >
            {i18n._("Add to Security as planned")}
          </Button>
          <Feedback error={planned.error} />
        </div>
      </Stack>
    </Modal>
  );
}
