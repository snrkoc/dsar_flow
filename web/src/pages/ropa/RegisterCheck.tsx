/**
 * "Do we have to keep a record?" (FADP art. 12, OPDo art. 24, GDPR art. 30 para. 5). The rules
 * suggest while the person answers; the person confirms the decision.
 */
import {
  Alert,
  Button,
  Checkbox,
  Group,
  MultiSelect,
  NumberInput,
  Paper,
  Radio,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import { useLingui } from "@lingui/react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { api } from "../../api";
import { Box } from "../../components/Box";
import { Feedback } from "../../components/Feedback";
import { Markdown } from "../../components/Markdown";
import { StatusPill } from "../../components/StatusPill";
import { COLORS, type Status } from "../../theme";
import { Loading, LoadError } from "../Loading";
import type { CheckAnswers, CheckPage, CheckResult, Choice, Ropa, Suggestion } from "./types";

const TONE: Record<string, Status> = {
  required: "todo",
  exempt: "done",
  to_review: "review",
  out_of_scope: "draft",
  not_applicable: "draft",
};

function Answer({
  label,
  value,
  onChange,
  answers,
  disabled,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  answers: Choice[];
  disabled: boolean;
}) {
  return (
    <Radio.Group label={label} value={value} onChange={onChange}>
      <Group gap={18} mt={6}>
        {answers.map((answer) => (
          <Radio key={answer.key} value={answer.key} label={answer.label} disabled={disabled} />
        ))}
      </Group>
    </Radio.Group>
  );
}

function SuggestionView({ title, suggestion }: { title: string; suggestion: Suggestion }) {
  return (
    <div style={{ marginBottom: 12 }}>
      <Group gap={8}>
        <Text fz={14} fw={600}>
          {title}
        </Text>
        <StatusPill status={TONE[suggestion.status] ?? "draft"}>{suggestion.label}</StatusPill>
      </Group>
      {suggestion.reasons.map((reason, index) => (
        <Text key={index} fz={13} mt={4}>
          • {reason.text}{" "}
          <Text span c={COLORS.muted} fz={12}>
            ({reason.reference})
          </Text>
        </Text>
      ))}
    </div>
  );
}

function SensitiveHelp({ orgId, check, sensitive }: { orgId: string; check: CheckPage; sensitive: Choice[] }) {
  const { i18n } = useLingui();
  const [categories, setCategories] = useState(check.ticked_sensitive);
  const [regular, setRegular] = useState(false);
  const [people, setPeople] = useState<number | string>(0);
  const hint = useQuery({
    queryKey: ["ropa-hint", orgId, categories, regular],
    queryFn: () =>
      api.post<{ text: string }>(`/api/orgs/${encodeURIComponent(orgId)}/ropa/check/hint`, { categories, regular }),
    placeholderData: keepPreviousData,
  });
  return (
    <Box collapsible title={i18n._("Help me decide")}>
      <Stack gap={8} px={18} py={12}>
        <Text fz={13} c={COLORS.muted}>
          {i18n._("There is no number in the law. Answer these questions; the tool gives a hint, you decide.")}
        </Text>
        <MultiSelect
          label={i18n._("Which sensitive data do you process?")}
          data={sensitive.map((c) => ({ value: c.key, label: c.label }))}
          value={categories}
          onChange={setCategories}
        />
        <Checkbox
          label={i18n._("Regularly and continuously (not only in isolated cases)")}
          checked={regular}
          onChange={(e) => setRegular(e.currentTarget.checked)}
        />
        <NumberInput
          label={i18n._("About how many people are concerned?")}
          min={0}
          max={10000000}
          value={people}
          onChange={setPeople}
          w={260}
        />
        {hint.data && <Text fz={14}>{i18n._("Hint: {text}", { text: hint.data.text })}</Text>}
        {Number(people) > 0 && (
          <Text fz={13} c={COLORS.muted}>
            {i18n._(
              "{people} people concerned. Also consider the volume per person, how long and how widely the data are processed.",
              { people: Number(people) },
            )}
          </Text>
        )}
      </Stack>
    </Box>
  );
}

function emptyAnswers(check: CheckPage): CheckAnswers {
  if (check.last) return { ...check.last.answers, year: new Date().getFullYear() };
  return {
    year: new Date().getFullYear(),
    headcount: Object.fromEntries(check.headcount.map((row) => [row.key, 0])),
    excluded: [],
    sensitive: "unsure",
    profiling: "unsure",
    gdpr_art9: "unsure",
    gdpr_occasional: "unsure",
    gdpr_risk: "unsure",
  };
}

export function RegisterCheck({ orgId, page }: { orgId: string; page: Ropa }) {
  const { i18n } = useLingui();
  const client = useQueryClient();
  const base = `/api/orgs/${encodeURIComponent(orgId)}/ropa/check`;
  const check = useQuery({ queryKey: ["ropa-check", orgId], queryFn: () => api.get<CheckPage>(base) });
  const [answers, setAnswers] = useState<CheckAnswers | null>(null);
  const [decision, setDecision] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (check.data && answers === null) setAnswers(emptyAnswers(check.data));
  }, [check.data, answers]);
  const result = useQuery({
    queryKey: ["ropa-evaluate", orgId, answers],
    queryFn: () => api.post<CheckResult>(`${base}/evaluate`, answers),
    enabled: answers !== null,
    placeholderData: keepPreviousData,
  });
  const suggested = result.data?.nlpd.status;
  useEffect(() => setDecision(suggested ?? null), [suggested]); // follows the suggestion
  const save = useMutation({
    mutationFn: () => api.post(base, { ...answers, decision, note }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["ropa-check", orgId] });
      client.invalidateQueries({ queryKey: ["ropa", orgId] });
      const label = check.data?.decisions.find((d) => d.key === decision)?.label ?? "";
      setMessage(
        i18n._("Check saved: {decision} ({year}).", { decision: label.toLowerCase(), year: answers?.year ?? "" }),
      );
    },
  });
  if (check.error) return <LoadError error={check.error} title={i18n._("Obligation check")} />;
  if (!check.data || !answers) return <Loading />;
  const data = check.data;
  const readOnly = !page.can_edit;
  const set = (part: Partial<CheckAnswers>) => {
    setMessage("");
    setAnswers({ ...answers, ...part });
  };
  const depends = data.headcount.filter((row) => row.may_exclude);
  return (
    <>
      <Box collapsible defaultOpen={!data.last} title={i18n._("When is a record required?")}>
        <div style={{ padding: "12px 18px" }}>
          <Markdown text={data.help} />
          <Text fz={12} c={COLORS.muted}>
            {data.legal_references}
          </Text>
        </div>
      </Box>
      <Group align="start" gap={14} wrap="nowrap">
        <div style={{ flex: 3, minWidth: 0 }}>
          <Box
            title={i18n._("1. Collaborators")}
            right={
              <Text fz={12} c={COLORS.muted}>
                {i18n._("Ordinance on Data Protection, OPDo art. 24")}
              </Text>
            }
          >
            <Stack gap={10} px={18} py={12}>
              <Text fz={13} c={COLORS.muted}>
                {i18n._("Count the people who work for the organisation on 1 January of the reference year.")}
              </Text>
              <NumberInput
                label={i18n._("Reference year")}
                min={2023}
                max={2100}
                value={answers.year}
                onChange={(v) => set({ year: Number(v) || answers.year })}
                w={160}
                disabled={readOnly}
              />
              <SimpleGrid cols={{ base: 1, md: 2 }}>
                {data.headcount.map((row) => (
                  <NumberInput
                    key={row.key}
                    label={row.label}
                    description={`${row.counted ? i18n._("Counted.") : i18n._("Not counted.")} ${i18n._("Basis: {basis}.", { basis: row.basis })}`}
                    min={0}
                    max={100000}
                    value={answers.headcount[row.key] ?? 0}
                    onChange={(v) => set({ headcount: { ...answers.headcount, [row.key]: Number(v) || 0 } })}
                    disabled={readOnly}
                  />
                ))}
              </SimpleGrid>
              <MultiSelect
                label={i18n._("Leave out (only if their working relationship does not make them collaborators)")}
                data={depends.map((row) => ({ value: row.key, label: row.label }))}
                value={answers.excluded}
                onChange={(value) => set({ excluded: value })}
                disabled={readOnly}
              />
              <Text fz={14}>
                {i18n._(
                  "Total counted: {total} collaborators (threshold {threshold}; members who only pay a fee are not counted).",
                  {
                    total: result.data?.collaborators ?? 0,
                    threshold: data.threshold,
                  },
                )}
              </Text>
            </Stack>
          </Box>
          <Box
            title={i18n._("2. Sensitive data on a large scale?")}
            right={
              <Text fz={12} c={COLORS.muted}>
                {i18n._("OPDo art. 24 let. a")}
              </Text>
            }
          >
            <Stack gap={10} px={18} py={12}>
              {data.sensitive_entries.length > 0 && (
                <Text fz={14}>
                  {i18n._("Entries with sensitive data: {entries}", { entries: data.sensitive_entries.join("; ") })}
                </Text>
              )}
              {data.unreviewed.length > 0 && (
                <Alert color="orange">
                  {i18n._(
                    "Possible sensitive data not yet reviewed in {entries}. Open the entry in Activities to decide.",
                    { entries: data.unreviewed.join(", ") },
                  )}
                </Alert>
              )}
              <Answer
                label={i18n._("Does the organisation process sensitive data on a large scale?")}
                value={answers.sensitive}
                onChange={(v) => set({ sensitive: v })}
                answers={data.answers}
                disabled={readOnly}
              />
            </Stack>
          </Box>
          <SensitiveHelp orgId={orgId} check={data} sensitive={page.choices.sensitive} />
          <Box
            title={i18n._("3. High-risk profiling?")}
            right={
              <Text fz={12} c={COLORS.muted}>
                {i18n._("OPDo art. 24 let. b")}
              </Text>
            }
          >
            <div style={{ padding: "12px 18px" }}>
              <Answer
                label={i18n._(
                  "Does the organisation combine data to assess essential aspects of people's personality automatically (high-risk profiling, FADP art. 5 let. g)?",
                )}
                value={answers.profiling}
                onChange={(v) => set({ profiling: v })}
                answers={data.answers}
                disabled={readOnly}
              />
            </div>
          </Box>
          {data.gdpr_asked && (
            <Box
              title={i18n._("4. GDPR")}
              right={
                <Text fz={12} c={COLORS.muted}>
                  {i18n._("art. 30 para. 5")}
                </Text>
              }
            >
              <Stack gap={12} px={18} py={12}>
                <Answer
                  label={i18n._("Special categories (GDPR art. 9) or criminal data (art. 10)?")}
                  value={answers.gdpr_art9}
                  onChange={(v) => set({ gdpr_art9: v })}
                  answers={data.answers}
                  disabled={readOnly}
                />
                <Answer
                  label={i18n._("Is all processing only occasional? (A member list kept all year is not.)")}
                  value={answers.gdpr_occasional}
                  onChange={(v) => set({ gdpr_occasional: v })}
                  answers={data.answers}
                  disabled={readOnly}
                />
                <Answer
                  label={i18n._("Is the processing likely to result in a risk to people's rights?")}
                  value={answers.gdpr_risk}
                  onChange={(v) => set({ gdpr_risk: v })}
                  answers={data.answers}
                  disabled={readOnly}
                />
              </Stack>
            </Box>
          )}
        </div>
        <Paper
          withBorder
          radius="md"
          p={18}
          style={{ flex: 2, borderColor: COLORS.border, position: "sticky", top: 12 }}
          data-testid="check-result"
        >
          <Text fw={600} mb={10}>
            {i18n._("Result")}
          </Text>
          {result.data && (
            <>
              <SuggestionView
                title={i18n._("Suggestion, Swiss law (FADP art. 12, OPDo art. 24)")}
                suggestion={result.data.nlpd}
              />
              {result.data.nlpd.scope === "risky_only" && (
                <Text fz={13} c={COLORS.muted} mb={10}>
                  {i18n._(
                    "Only the activities with large-scale sensitive data or high-risk profiling must be in the record; recording the others is recommended.",
                  )}
                </Text>
              )}
              <SuggestionView title={i18n._("Suggestion, GDPR")} suggestion={result.data.gdpr} />
            </>
          )}
          <Feedback error={result.error} />
          {!readOnly && (
            <Stack gap={10} mt={10}>
              <Select
                label={i18n._("Your decision (Swiss law)")}
                data={data.decisions.map((d) => ({ value: d.key, label: d.label }))}
                value={decision}
                onChange={setDecision}
                allowDeselect={false}
              />
              <TextInput
                label={i18n._("Note (required if your decision differs from the suggestion)")}
                value={note}
                onChange={(e) => setNote(e.currentTarget.value)}
                maxLength={1000}
              />
              <Button onClick={() => save.mutate()} loading={save.isPending} disabled={!decision}>
                {i18n._("Confirm and save")}
              </Button>
              <Feedback error={save.error} success={message} />
            </Stack>
          )}
          {data.last && (
            <Text fz={12} c={COLORS.muted} mt={12}>
              {i18n._("Last confirmed check ({year}): {decision}, {collaborators} collaborators, by {who} on {day}.", {
                year: data.last.year,
                decision: data.last.decision_label,
                collaborators: data.last.collaborators,
                who: data.last.by,
                day: data.last.on,
              })}
            </Text>
          )}
          <Text fz={12} c={COLORS.muted} mt={8}>
            {data.legal_references}
          </Text>
        </Paper>
      </Group>
    </>
  );
}
