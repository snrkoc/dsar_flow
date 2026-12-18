/**
 * "Is a DPIA needed?" Three steps from the FDPIC fact sheet. The rules suggest answers from the
 * RoPA, Processors and setup wizard and give the result while the person answers; the person
 * confirms and decides (FADP art. 22).
 */
import { Alert, Button, Group, MultiSelect, Paper, Radio, SimpleGrid, Stack, Text, TextInput } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";

import { api } from "../../api";
import { Box } from "../../components/Box";
import { Feedback } from "../../components/Feedback";
import { StatusPill } from "../../components/StatusPill";
import { COLORS, type Status } from "../../theme";
import type { CheckView, DpiaPage, Question } from "./types";

const RESULT_TONE: Record<string, Status> = {
  required: "todo",
  recommended: "review",
  to_review: "review",
  not_needed: "done",
};

function Ask({
  question,
  value,
  onChange,
  view,
  disabled,
}: {
  question: Question;
  value: string;
  onChange: (value: string) => void;
  view: CheckView;
  disabled: boolean;
}) {
  const { i18n } = useLingui();
  return (
    <div data-testid={`question-${question.key}`}>
      <Radio.Group
        label={question.text}
        description={`${question.help} (${question.reference})`}
        value={value}
        onChange={onChange}
      >
        <Group gap={18} mt={6}>
          {view.answer_choices.map((answer) => (
            <Radio key={answer.key} value={answer.key} label={answer.label} disabled={disabled} />
          ))}
        </Group>
      </Radio.Group>
      {question.source && (
        <Text fz={12} c={COLORS.muted} mt={4}>
          {i18n._("Suggested from: {source}", { source: question.source })}
        </Text>
      )}
    </div>
  );
}

function Planned({ orgId, onAdded }: { orgId: string; onAdded: (id: number) => void }) {
  const { i18n } = useLingui();
  const client = useQueryClient();
  const [name, setName] = useState("");
  const [purpose, setPurpose] = useState("");
  const add = useMutation({
    mutationFn: () =>
      api.post<{ id: number }>(`/api/orgs/${encodeURIComponent(orgId)}/dpia/planned`, { name, purpose }),
    onSuccess: (made) => {
      client.invalidateQueries({ queryKey: ["dpia", orgId] });
      client.invalidateQueries({ queryKey: ["ropa", orgId] });
      setName("");
      setPurpose("");
      onAdded(made.id);
    },
  });
  return (
    <Box collapsible title={i18n._("A planned processing that is not in the RoPA yet")}>
      <div style={{ padding: "12px 18px" }}>
        <SimpleGrid cols={{ base: 1, md: 2 }}>
          <TextInput
            label={i18n._("Name")}
            placeholder={i18n._("e.g. Video cameras at the entrance")}
            value={name}
            onChange={(event) => setName(event.currentTarget.value)}
          />
          <TextInput
            label={i18n._("Purpose")}
            placeholder={i18n._("e.g. protect the building")}
            value={purpose}
            onChange={(event) => setPurpose(event.currentTarget.value)}
          />
        </SimpleGrid>
        <Button
          mt={10}
          size="xs"
          variant="default"
          disabled={!name.trim()}
          loading={add.isPending}
          onClick={() => add.mutate()}
        >
          {i18n._("Add as draft RoPA activity")}
        </Button>
        <Feedback error={add.error} />
      </div>
    </Box>
  );
}

export function CheckTab({ orgId, page, preselected }: { orgId: string; page: DpiaPage; preselected: string[] }) {
  const { i18n } = useLingui();
  const navigate = useNavigate();
  const client = useQueryClient();
  const known = new Set(page.activities.map((a) => a.key));
  const [ids, setIds] = useState<string[]>(preselected.filter((id) => known.has(id)));
  const [answers, setAnswers] = useState<Record<string, string> | null>(null);
  const [decision, setDecision] = useState<string>("");
  const [reason, setReason] = useState("");
  const [added, setAdded] = useState("");
  const base = `/api/orgs/${encodeURIComponent(orgId)}/dpia`;
  const activityIds = ids.map(Number);
  const query = useQuery({
    queryKey: ["dpia-check", orgId, ids, answers],
    queryFn: () => api.post<CheckView>(`${base}/check/evaluate`, { activity_ids: activityIds, answers }),
    enabled: ids.length > 0,
    placeholderData: keepPreviousData,
  });
  const view = ids.length ? query.data : undefined;
  useEffect(() => {
    if (answers === null && view) setAnswers(view.answers); // start from the suggestions
  }, [answers, view]);
  useEffect(() => {
    if (view) setDecision(view.result === "not_needed" ? "dont" : "do");
  }, [view?.result]); // eslint-disable-line react-hooks/exhaustive-deps
  const confirm = useMutation({
    mutationFn: () =>
      api.post<{ check_id: number; dpia_id: number | null }>(`${base}/check`, {
        activity_ids: activityIds,
        answers: answers ?? {},
        decision,
        reason,
      }),
    onSuccess: (done) => {
      client.invalidateQueries({ queryKey: ["dpia", orgId] });
      if (done.dpia_id)
        navigate(`/dpia?record=${done.dpia_id}`, {
          state: { saved: i18n._("Check confirmed. The DPIA is started: fill in the sections below.") },
        });
      else navigate("/dpia?tab=overview", { state: { saved: i18n._("Check confirmed and kept as evidence.") } });
    },
  });
  const choose = (value: string[]) => {
    setIds(value);
    setAnswers(null);
    setAdded("");
  };
  const set = (key: string) => (value: string) => setAnswers((before) => ({ ...(before ?? {}), [key]: value }));
  const readOnly = !page.can_edit;
  const ask = (question: Question) => (
    <Ask
      key={question.key}
      question={question}
      value={answers?.[question.key] ?? ""}
      onChange={set(question.key)}
      view={view!}
      disabled={readOnly}
    />
  );
  return (
    <>
      <Text fz={14} mb={12}>
        {i18n._(
          "Three steps from the FDPIC fact sheet: factors that always mean a high risk, notable factors, and an overall view. Answers are suggested from your RoPA, processors and setup wizard; check and change them.",
        )}
      </Text>
      {page.can_edit && (
        <Planned
          orgId={orgId}
          onAdded={(id) => {
            choose([String(id)]);
            setAdded(i18n._("Draft activity added to the RoPA. Complete it there later."));
          }}
        />
      )}
      {added && <Feedback success={added} />}
      <MultiSelect
        my={14}
        label={i18n._("Activities to check (several only if they are similar, FADP art. 22 para. 1)")}
        placeholder={i18n._("Choose one or more RoPA activities")}
        data={page.activities.map((a) => ({ value: a.key, label: a.label }))}
        value={ids}
        onChange={choose}
        searchable
      />
      <Feedback error={query.error} />
      {view && answers !== null && (
        <>
          <Box title={i18n._("Step 1. Factors that always mean a high risk")}>
            <Stack p={18} gap={16}>
              {view.absolute.map(ask)}
            </Stack>
          </Box>
          <Box title={i18n._("Step 2. Notable risk factors")}>
            <Stack p={18} gap={16}>
              {view.notable.map(ask)}
            </Stack>
          </Box>
          <Box title={i18n._("Step 3. Overall view")}>
            <Stack p={18} gap={10}>
              {view.hints.map((hint) => (
                <Text key={hint} fz={13} c={COLORS.muted}>
                  {hint}
                </Text>
              ))}
              {ask(view.overall)}
            </Stack>
          </Box>
          {view.show_exemptions && (
            <Box title={i18n._("Exemptions (private organisations only)")}>
              <Stack p={18} gap={16}>
                {view.exemptions.map(ask)}
              </Stack>
            </Box>
          )}
          <Paper withBorder radius="md" p={18} mb={14} data-testid="dpia-result" style={{ borderColor: COLORS.border }}>
            <Text fw={600} mb={6}>
              {i18n._("Result:")} <StatusPill status={RESULT_TONE[view.result]}>{view.result_label}</StatusPill>
            </Text>
            <ul style={{ margin: "4px 0", paddingLeft: 20 }}>
              {view.reasons.map((reason, index) => (
                <li key={index}>
                  <Text fz={14} span>
                    {reason.text}
                  </Text>{" "}
                  <Text fz={12} span c={COLORS.muted}>
                    ({reason.reference})
                  </Text>
                </li>
              ))}
            </ul>
            {view.gdpr_note && (
              <Text fz={13} c={COLORS.muted}>
                {view.gdpr_note}
              </Text>
            )}
          </Paper>
          {page.can_edit && (
            <Box title={i18n._("Your decision")}>
              <Stack p={18} gap={10}>
                <Radio.Group value={decision} onChange={setDecision}>
                  <Group gap={18}>
                    <Radio value="do" label={i18n._("We do a DPIA")} />
                    <Radio value="dont" label={i18n._("We do not do a DPIA")} />
                  </Group>
                </Radio.Group>
                <TextInput
                  label={i18n._("Reason (required if you do not do a recommended DPIA)")}
                  value={reason}
                  onChange={(event) => setReason(event.currentTarget.value)}
                />
                <Group>
                  <Button onClick={() => confirm.mutate()} loading={confirm.isPending}>
                    {i18n._("Confirm as {who}", { who: view.signer })}
                  </Button>
                </Group>
                <Feedback error={confirm.error} />
              </Stack>
            </Box>
          )}
        </>
      )}
      {ids.length === 0 && page.activities.length === 0 && (
        <Alert color="blue">{i18n._("No processing activity in the RoPA yet. Add your activities there first.")}</Alert>
      )}
    </>
  );
}
