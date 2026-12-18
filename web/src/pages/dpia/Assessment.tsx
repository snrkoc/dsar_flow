/**
 * One assessment: the result at a glance (both heat maps, what it means, what is missing), the
 * eight sections, the risks, approval by a named person, the consultation of the authority and
 * the approved versions. An approved version is locked; a new version reopens it.
 */
import {
  Alert,
  Button,
  Checkbox,
  Group,
  Modal,
  Paper,
  Radio,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Textarea,
  TextInput,
} from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { api } from "../../api";
import { Box } from "../../components/Box";
import { Feedback } from "../../components/Feedback";
import { StatusPill } from "../../components/StatusPill";
import { COLORS, STATUS, type Status } from "../../theme";
import { Loading, LoadError } from "../Loading";
import { STATUS_TONE } from "./DpiaPage";
import { HeatMap } from "./HeatMap";
import { RiskEditor } from "./RiskEditor";
import type { Assessment, Risk, Section } from "./types";

export const LEVEL_TONE: Record<string, Status> = { low: "done", medium: "review", high: "todo", very_high: "todo" };
const RESULT_TONE: Record<string, Status> = { high: "todo", reduced: "done", incomplete: "draft" };
const ADVICE_TONE: Record<string, Status> = { high: "todo", done: "done", info: "draft" };

function SectionForm({
  section,
  item,
  base,
  onSaved,
  extra,
}: {
  section: Section;
  item: Assessment;
  base: string;
  onSaved: (message: string) => void;
  extra?: React.ReactNode;
}) {
  const { i18n } = useLingui();
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(section.fields.map((f) => [f.key, f.value])),
  );
  const [principles, setPrinciples] = useState<Record<string, string>>(
    Object.fromEntries(item.principles.map((p) => [p.key, p.value])),
  );
  const withPrinciples = section.key === "processing";
  const save = useMutation({
    mutationFn: async () => {
      await api.put(`${base}/${item.id}/sections/${section.key}`, { values });
      if (withPrinciples) await api.put(`${base}/${item.id}/sections/principles`, { values: principles });
    },
    onSuccess: () => onSaved(i18n._("Section saved.")),
  });
  const readOnly = !item.can_edit;
  return (
    <Stack p={18} gap={10} data-testid={`section-${section.key}`}>
      {extra}
      {section.fields.map((field) => (
        <Textarea
          key={field.key}
          label={field.label + (field.required ? " *" : "")}
          autosize
          minRows={2}
          value={values[field.key] ?? ""}
          disabled={readOnly}
          onChange={(event) => {
            const value = event.currentTarget.value;
            setValues((before) => ({ ...before, [field.key]: value }));
          }}
        />
      ))}
      {withPrinciples && (
        <>
          <Text fw={600} mt={6}>
            {i18n._("Data protection principles")}
          </Text>
          {item.principles.map((principle) => (
            <Radio.Group
              key={principle.key}
              label={`${principle.text} (${principle.reference})`}
              value={principles[principle.key] ?? ""}
              onChange={(value) => setPrinciples((before) => ({ ...before, [principle.key]: value }))}
            >
              <Group gap={18} mt={4}>
                {item.choices.principle_answers.map((answer) => (
                  <Radio key={answer.key} value={answer.key} label={answer.label} disabled={readOnly} />
                ))}
              </Group>
            </Radio.Group>
          ))}
        </>
      )}
      {!readOnly && (
        <Group>
          <Button size="xs" onClick={() => save.mutate()} loading={save.isPending}>
            {i18n._("Save")}
          </Button>
        </Group>
      )}
      <Feedback error={save.error} />
    </Stack>
  );
}

function RisksTable({ item, base, onSaved }: { item: Assessment; base: string; onSaved: (message: string) => void }) {
  const { i18n } = useLingui();
  const [open, setOpen] = useState<Risk | null>(null);
  const [pick, setPick] = useState<string | null>(null);
  const [custom, setCustom] = useState("");
  const add = useMutation({
    mutationFn: () => api.post(`${base}/${item.id}/risks`, pick === "custom" ? { title: custom } : { risk_key: pick }),
    onSuccess: () => {
      setPick(null);
      setCustom("");
      onSaved(i18n._("Risk added."));
    },
  });
  return (
    <>
      <Text px={18} pt={10} fz={13} c={COLORS.muted}>
        {i18n._(
          "Rate each risk before and after the measures. The level comes from a fixed 4 x 4 matrix (likelihood x severity).",
        )}
      </Text>
      <Table verticalSpacing={8} horizontalSpacing={18}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{i18n._("Risk")}</Table.Th>
            <Table.Th>{i18n._("Before")}</Table.Th>
            <Table.Th>{i18n._("After")}</Table.Th>
            <Table.Th>{i18n._("Measures")}</Table.Th>
            <Table.Th />
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {item.risks.map((risk) => {
            const count = risk.measure_rows.length + (risk.other_measures ? 1 : 0);
            return (
              <Table.Tr key={risk.id} data-testid="dpia-risk">
                <Table.Td>
                  <Text fz={14}>
                    <b>{risk.number}.</b> {risk.title}
                  </Text>
                  {risk.cannot_influence && (
                    <Text fz={12} c={COLORS.muted}>
                      {i18n._("Outside our control")}
                    </Text>
                  )}
                </Table.Td>
                <Table.Td>
                  <StatusPill status={LEVEL_TONE[risk.before] ?? "draft"}>{risk.before_label}</StatusPill>
                </Table.Td>
                <Table.Td>
                  <StatusPill status={LEVEL_TONE[risk.after] ?? "draft"}>{risk.after_label}</StatusPill>
                </Table.Td>
                <Table.Td>
                  <Text fz={13} c={count ? undefined : COLORS.muted}>
                    {count ? i18n._("{count} measure(s)", { count }) : i18n._("none yet")}
                    {risk.weak > 0 && (
                      <Text span fz={13} c={STATUS.review.number}>
                        {" "}
                        · {i18n._("{weak} not in place", { weak: risk.weak })}
                      </Text>
                    )}
                  </Text>
                </Table.Td>
                <Table.Td>
                  {item.can_edit && (
                    <Button size="xs" variant="default" onClick={() => setOpen(risk)}>
                      {i18n._("Rate")}
                    </Button>
                  )}
                </Table.Td>
              </Table.Tr>
            );
          })}
        </Table.Tbody>
      </Table>
      {item.can_edit && (
        <Group px={18} py={12} align="flex-end" style={{ borderTop: `1px solid ${COLORS.rowLine}` }}>
          <Select
            label={i18n._("Add a risk")}
            w={360}
            data={[
              ...item.choices.risks.map((c) => ({ value: c.key, label: c.label })),
              { value: "custom", label: i18n._("Other risk (describe it)") },
            ]}
            value={pick}
            onChange={setPick}
          />
          {pick === "custom" && (
            <TextInput
              label={i18n._("Describe the risk")}
              w={300}
              value={custom}
              onChange={(event) => setCustom(event.currentTarget.value)}
            />
          )}
          <Button
            variant="default"
            disabled={!pick || (pick === "custom" && !custom.trim())}
            onClick={() => add.mutate()}
            loading={add.isPending}
          >
            {i18n._("Add")}
          </Button>
        </Group>
      )}
      <div style={{ padding: "0 18px" }}>
        <Feedback error={add.error} />
      </div>
      {open && (
        <RiskEditor
          base={base}
          item={item}
          risk={open}
          onClose={() => setOpen(null)}
          onSaved={(message) => {
            setOpen(null);
            onSaved(message);
          }}
        />
      )}
    </>
  );
}

function Approval({ item, base, onSaved }: { item: Assessment; base: string; onSaved: (message: string) => void }) {
  const { i18n } = useLingui();
  const [acceptable, setAcceptable] = useState("");
  const [reason, setReason] = useState("");
  const [review, setReview] = useState("");
  const approve = useMutation({
    mutationFn: () => api.post(`${base}/${item.id}/approve`, { acceptable, reason, review_date: review }),
    onSuccess: () => onSaved(i18n._("DPIA approved and locked.")),
  });
  return (
    <Stack p={18} gap={10}>
      <Text fz={14}>
        {i18n._("Computed by the rules:")}{" "}
        <StatusPill status={RESULT_TONE[item.result]}>{item.result_label}</StatusPill>
      </Text>
      <Text fz={12} c={COLORS.muted}>
        {i18n._("High when at least one risk stays high or very high after the measures (FADP art. 23 para. 1).")}
      </Text>
      {item.can_edit && (
        <>
          <Radio.Group label={i18n._("Is the remaining risk acceptable?")} value={acceptable} onChange={setAcceptable}>
            <Group gap={18} mt={4}>
              {item.choices.acceptable.map((c) => (
                <Radio key={c.key} value={c.key} label={c.label} />
              ))}
            </Group>
          </Radio.Group>
          <Textarea
            label={i18n._("Reason for your decision")}
            autosize
            minRows={2}
            value={reason}
            onChange={(event) => setReason(event.currentTarget.value)}
          />
          <TextInput
            type="date"
            w={220}
            label={i18n._("Next review")}
            description={i18n._("Empty: in 12 months.")}
            value={review}
            onChange={(event) => setReview(event.currentTarget.value)}
          />
          <Group>
            <Button onClick={() => approve.mutate()} loading={approve.isPending}>
              {i18n._("Approve as {who}", { who: item.signer })}
            </Button>
          </Group>
          <Feedback error={approve.error} />
        </>
      )}
    </Stack>
  );
}

function ConsultationBox({ item, base, onSaved }: { item: Assessment; base: string; onSaved: (m: string) => void }) {
  const { i18n } = useLingui();
  const data = item.consultation;
  const [form, setForm] = useState({
    adviser_consulted: data.adviser_consulted,
    adviser_date: data.adviser_date,
    fdpic_sent: data.fdpic_sent,
    fdpic_extended: data.fdpic_extended,
    fdpic_answer: data.fdpic_answer,
    eu_sent: data.eu_sent,
    eu_extended: data.eu_extended,
  });
  const save = useMutation({
    mutationFn: () => api.put(`${base}/${item.id}/consultation`, form),
    onSuccess: () => onSaved(i18n._("Consultation saved.")),
  });
  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) =>
    setForm((before) => ({ ...before, [key]: value }));
  return (
    <Stack p={18} gap={10} data-testid="consultation">
      {!data.required && (
        <Text fz={14}>
          {i18n._(
            "Not required while the residual risk is not high (FADP art. 23 para. 1). You may still send the DPIA voluntarily.",
          )}
        </Text>
      )}
      {data.required && data.adviser_hint && (
        <Alert color="blue">{i18n._("Your organisation has a data protection adviser: consult them first.")}</Alert>
      )}
      {data.duties.length > 0 && (
        <ul style={{ margin: 0, paddingLeft: 20 }}>
          {data.duties.map((duty) => (
            <li key={duty.key}>
              <Text fz={14} span>
                {duty.text}
              </Text>{" "}
              <Text fz={12} span c={COLORS.muted}>
                ({duty.reference})
              </Text>
              {duty.sent && (
                <Text fz={13} span>
                  {" "}
                  {i18n._("Sent {sent}; answer expected by {due}.", { sent: duty.sent, due: duty.due })}
                </Text>
              )}
            </li>
          ))}
        </ul>
      )}
      {data.required && item.can_edit && (
        <>
          <Checkbox
            label={i18n._(
              "We consulted our data protection adviser instead of the FDPIC, and the adviser meets the conditions of FADP art. 10 para. 3",
            )}
            description={data.adviser_help}
            disabled={!data.has_adviser}
            checked={form.adviser_consulted}
            onChange={(event) => set("adviser_consulted", event.currentTarget.checked)}
          />
          <SimpleGrid cols={{ base: 1, md: 2 }}>
            <TextInput
              type="date"
              label={i18n._("Adviser consulted on")}
              value={form.adviser_date}
              onChange={(event) => set("adviser_date", event.currentTarget.value)}
            />
            <div />
            <TextInput
              type="date"
              label={i18n._("Sent to the FDPIC on")}
              value={form.fdpic_sent}
              onChange={(event) => set("fdpic_sent", event.currentTarget.value)}
            />
            <Checkbox
              mt={28}
              label={i18n._("The FDPIC extended its deadline by one month")}
              checked={form.fdpic_extended}
              onChange={(event) => set("fdpic_extended", event.currentTarget.checked)}
            />
            {data.gdpr && (
              <>
                <TextInput
                  type="date"
                  label={i18n._("Sent to the EU authority on")}
                  value={form.eu_sent}
                  onChange={(event) => set("eu_sent", event.currentTarget.value)}
                />
                <Checkbox
                  mt={28}
                  label={i18n._("The EU authority extended by six weeks")}
                  checked={form.eu_extended}
                  onChange={(event) => set("eu_extended", event.currentTarget.checked)}
                />
              </>
            )}
          </SimpleGrid>
          <Textarea
            label={i18n._("Answer received (summary)")}
            autosize
            minRows={2}
            value={form.fdpic_answer}
            onChange={(event) => set("fdpic_answer", event.currentTarget.value)}
          />
          <Group>
            <Button size="xs" onClick={() => save.mutate()} loading={save.isPending}>
              {i18n._("Save")}
            </Button>
          </Group>
          <Feedback error={save.error} />
        </>
      )}
    </Stack>
  );
}

function Locked({ item, base, onSaved }: { item: Assessment; base: string; onSaved: (m: string) => void }) {
  const { i18n } = useLingui();
  const [ended, setEnded] = useState(new Date().toISOString().slice(0, 10));
  const [asking, setAsking] = useState(false);
  const version = useMutation({
    mutationFn: () => api.post(`${base}/${item.id}/new-version`),
    onSuccess: () => onSaved(i18n._("New draft version started.")),
  });
  const end = useMutation({
    mutationFn: () => api.post(`${base}/${item.id}/ended`, { ended }),
    onSuccess: () => {
      setAsking(false);
      onSaved(i18n._("End date saved: the DPIA is kept two more years (OPDo art. 14)."));
    },
  });
  return (
    <>
      <Alert color="green" mb={10}>
        {i18n._("Approved by {who} on {date} ({acceptable}). Next review {review}. This version is locked.", {
          who: item.approved_by,
          date: item.approved_on,
          acceptable: item.acceptable_label,
          review: item.review_date,
        })}
        {item.decision_reason && (
          <Text fz={13} mt={4}>
            {i18n._("Reason: {reason}", { reason: item.decision_reason })}
          </Text>
        )}
        {item.ended_at && (
          <Text fz={13} mt={4}>
            {i18n._("Processing ended on {ended}; keep until {until} (OPDo art. 14).", {
              ended: item.ended_at,
              until: item.keep_until,
            })}
          </Text>
        )}
      </Alert>
      {item.changed_activities.length > 0 && (
        <Alert color="orange" mb={10}>
          {i18n._("Changed in the RoPA since approval: {activities}. Review the DPIA (GDPR art. 35 para. 11).", {
            activities: item.changed_activities.join(", "),
          })}
        </Alert>
      )}
      {item.may_edit && (
        <Group mb={14}>
          <Button size="xs" onClick={() => version.mutate()} loading={version.isPending}>
            {i18n._("Start a new version")}
          </Button>
          <Button size="xs" variant="default" onClick={() => setAsking(true)}>
            {i18n._("Processing ended")}
          </Button>
        </Group>
      )}
      <Feedback error={version.error} />
      <Modal opened={asking} onClose={() => setAsking(false)} title={i18n._("Processing ended")}>
        <TextInput
          type="date"
          label={i18n._("End date")}
          value={ended}
          onChange={(e) => setEnded(e.currentTarget.value)}
        />
        <Button mt={12} onClick={() => end.mutate()} loading={end.isPending}>
          {i18n._("Save end date")}
        </Button>
        <Feedback error={end.error} />
      </Modal>
    </>
  );
}

export function AssessmentView({ orgId, record }: { orgId: string; record: string }) {
  const { i18n } = useLingui();
  const client = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const base = `/api/orgs/${encodeURIComponent(orgId)}/dpia`;
  const [message, setMessage] = useState<string>((location.state as { saved?: string } | null)?.saved ?? "");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [refills, setRefills] = useState(0);
  const query = useQuery({
    queryKey: ["dpia-item", orgId, record],
    queryFn: () => api.get<Assessment>(`${base}/${encodeURIComponent(record)}`),
  });
  const refresh = (text: string) => {
    client.invalidateQueries({ queryKey: ["dpia", orgId] });
    client.invalidateQueries({ queryKey: ["dpia-item", orgId] });
    setMessage(text);
  };
  const refill = useMutation({
    mutationFn: () => api.post(`${base}/${record}/refill`),
    onSuccess: () => {
      setRefills((count) => count + 1);
      refresh(i18n._("Empty fields filled."));
    },
  });
  const remove = useMutation({
    mutationFn: () => api.delete(`${base}/${record}`),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["dpia", orgId] });
      navigate("/dpia?tab=assess", { state: { deleted: query.data?.ref } });
    },
  });
  if (query.error) return <LoadError error={query.error} title={i18n._("DPIA")} />;
  if (!query.data) return <Loading />;
  const item = query.data;
  const section = (key: string) => item.sections.find((s) => s.key === key)!;
  const missingNote = (count: number) =>
    count ? (
      <Text fz={12} c={STATUS.todo.number}>
        {i18n._("{count} missing", { count })}
      </Text>
    ) : undefined;
  // a new version of the sections forms after each save keeps them in step with the server
  const formKey = `${item.version}-${item.status}`;
  return (
    <div data-testid="dpia-assessment">
      <Group justify="space-between" mb={10} align="flex-start">
        <div>
          <Text fz={20} fw={700}>
            {item.ref} · {item.title}
          </Text>
          <Group gap={8} mt={4}>
            <StatusPill status={STATUS_TONE[item.status]}>{item.status_label}</StatusPill>
            <StatusPill status={RESULT_TONE[item.result] ?? "draft"}>{item.result_label}</StatusPill>
            <Text fz={13} c={COLORS.muted}>
              {i18n._("version {version}", { version: item.version })} · {item.activities.join(", ")}
            </Text>
          </Group>
        </div>
        <Group gap={8}>
          <Button component="a" href={`${base}/${item.id}/export.md`} variant="default" size="xs">
            {i18n._("Download (Markdown)")}
          </Button>
          <Button variant="default" size="xs" onClick={() => navigate("/dpia?tab=assess")}>
            {i18n._("Back to the list")}
          </Button>
        </Group>
      </Group>
      <Feedback success={message} />
      {item.locked && <Locked item={item} base={base} onSaved={refresh} />}
      <SimpleGrid cols={{ base: 1, md: 3 }} my={14}>
        <Paper withBorder radius="md" p={10} style={{ borderColor: COLORS.border }}>
          <HeatMap
            title={i18n._("Before the measures")}
            cells={item.matrix}
            after={false}
            likelihood={item.choices.likelihood}
            severity={item.choices.severity}
            axisLikelihood={i18n._("Likelihood")}
            axisSeverity={i18n._("Severity")}
          />
        </Paper>
        <Paper withBorder radius="md" p={10} style={{ borderColor: COLORS.border }}>
          <HeatMap
            title={i18n._("After the measures")}
            cells={item.matrix}
            after
            likelihood={item.choices.likelihood}
            severity={item.choices.severity}
            axisLikelihood={i18n._("Likelihood")}
            axisSeverity={i18n._("Severity")}
          />
        </Paper>
        <Paper
          withBorder
          radius="md"
          p={14}
          data-testid="dpia-advice"
          style={{
            borderColor: STATUS[ADVICE_TONE[item.advice.level]].fg,
            background: STATUS[ADVICE_TONE[item.advice.level]].bg,
          }}
        >
          <Text fw={700} fz={16} c={STATUS[ADVICE_TONE[item.advice.level]].fg} mb={6}>
            {item.advice.title}
          </Text>
          <Text fz={14}>{item.advice.text}</Text>
          <Text fz={12} c={COLORS.muted} mt={4}>
            {item.advice.reference}
          </Text>
          {item.advice.appoint && (
            <Text fz={13} mt={6}>
              {item.advice.appoint}
            </Text>
          )}
          {!item.locked && (
            <Text fz={13} mt={10} fw={600}>
              {item.percent < 100
                ? i18n._("{percent}% complete: {done} of {total} done", {
                    percent: item.percent,
                    done: item.done,
                    total: item.total,
                  })
                : i18n._("Everything is filled in. Approve it in section 7.")}
            </Text>
          )}
        </Paper>
      </SimpleGrid>
      {item.risks.length > 0 && (
        <Text fz={12} c={COLORS.muted} mb={10}>
          {item.risks.map((r) => `${r.number}. ${r.title}`).join("  ·  ")}
        </Text>
      )}
      {!item.locked && item.missing.length > 0 && (
        <Box
          collapsible
          title={i18n._("Complete these parts before approval")}
          right={missingNote(item.missing.length)}
        >
          <ul style={{ margin: "10px 0", paddingRight: 18 }}>
            {item.missing.map((text, index) => (
              <li key={index}>
                <Text fz={13}>{text}</Text>
              </li>
            ))}
          </ul>
        </Box>
      )}
      {item.warnings.map((text) => (
        <Alert key={text} color="orange" mb={10}>
          {text}
        </Alert>
      ))}
      {["responsible", "context"].map((key) => (
        <Box key={key} collapsible title={section(key).title} right={missingNote(section(key).missing)}>
          <SectionForm key={formKey} section={section(key)} item={item} base={base} onSaved={refresh} />
        </Box>
      ))}
      <Box collapsible title={section("processing").title} right={missingNote(section("processing").missing)}>
        <SectionForm
          key={`${formKey}-${refills}`}
          section={section("processing")}
          item={item}
          base={base}
          onSaved={refresh}
          extra={
            item.can_edit && (
              <Group>
                <Button size="xs" variant="default" onClick={() => refill.mutate()} loading={refill.isPending}>
                  {i18n._("Fill empty fields from the RoPA and Processors")}
                </Button>
              </Group>
            )
          }
        />
      </Box>
      <Box
        title={i18n._("4 to 6. Risks, measures and residual risks")}
        right={
          <Text fz={12} c={COLORS.muted}>
            {i18n._("{count} risk(s)", { count: item.risks.length })}
          </Text>
        }
      >
        <RisksTable item={item} base={base} onSaved={refresh} />
        <SectionForm key={formKey} section={section("residual")} item={item} base={base} onSaved={refresh} />
      </Box>
      <Box collapsible defaultOpen={!item.locked} title={i18n._("7. Result")}>
        <Approval key={formKey} item={item} base={base} onSaved={refresh} />
      </Box>
      <Box
        collapsible
        defaultOpen={item.consultation.required && !item.locked}
        title={i18n._("8. Consultation of the authority")}
      >
        <ConsultationBox key={formKey} item={item} base={base} onSaved={refresh} />
      </Box>
      {item.versions.length > 0 && (
        <Box
          collapsible
          title={i18n._("Approved versions")}
          right={
            <Text fz={12} c={COLORS.muted}>
              {item.versions.length}
            </Text>
          }
        >
          <Stack p={18} gap={4}>
            {item.versions.map((v) => (
              <Text key={v.version} fz={13}>
                {i18n._("Version {version}: approved by {who} on {date}, {result}", {
                  version: v.version,
                  who: v.approved_by,
                  date: v.approved_at,
                  result: v.result_label.toLowerCase(),
                })}
              </Text>
            ))}
          </Stack>
        </Box>
      )}
      {item.can_delete ? (
        item.may_edit ? (
          <Button variant="subtle" color="red" size="xs" onClick={() => setConfirmDelete(true)}>
            {item.locked ? i18n._("Delete this DPIA") : i18n._("Delete this draft")}
          </Button>
        ) : null
      ) : (
        <Text fz={12} c={COLORS.muted}>
          {item.delete_note}
        </Text>
      )}
      <Modal
        opened={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title={i18n._("Delete {ref}?", { ref: item.ref })}
      >
        <Text fz={14}>{i18n._("The DPIA, its risks and its approved versions are deleted for good.")}</Text>
        <Group mt={14}>
          <Button color="red" onClick={() => remove.mutate()} loading={remove.isPending}>
            {i18n._("Delete")}
          </Button>
          <Button variant="default" onClick={() => setConfirmDelete(false)}>
            {i18n._("Cancel")}
          </Button>
        </Group>
        <Feedback error={remove.error} />
      </Modal>
    </div>
  );
}
