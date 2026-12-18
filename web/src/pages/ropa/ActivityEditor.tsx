/**
 * One RoPA entry: the six parts of FADP art. 12 para. 2, the sensitive-data hints, the consent
 * fields still empty, and the data processors and security measures kept on other pages.
 */
import { Alert, Button, Group, MultiSelect, Paper, Select, Stack, Text, Textarea, TextInput } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { api } from "../../api";
import { Box } from "../../components/Box";
import { Feedback } from "../../components/Feedback";
import { Markdown } from "../../components/Markdown";
import { PageLink } from "../../components/PageLink";
import { RowsEditor } from "../../components/RowsEditor";
import { StatusPill } from "../../components/StatusPill";
import { COLORS } from "../../theme";
import { Loading, LoadError } from "../Loading";
import { EMPTY_ACTIVITY, type ActivityIn, type ActivityOut, type Ropa, type Saved } from "./types";

function toInput(activity: ActivityOut): ActivityIn {
  const input = { ...EMPTY_ACTIVITY };
  for (const key of Object.keys(EMPTY_ACTIVITY) as (keyof ActivityIn)[]) {
    (input as Record<string, unknown>)[key] = activity[key];
  }
  // shown as "A, B" in one field; the API strips the spaces again
  input.joint_controllers = activity.joint_controllers.map((name, index) => (index ? ` ${name}` : name));
  return input;
}

function Part({
  number,
  title,
  note,
  children,
}: {
  number: number;
  title: string;
  note: string;
  children: React.ReactNode;
}) {
  return (
    <Box
      title={`${number}. ${title}`}
      right={
        <Text fz={12} c={COLORS.muted}>
          {note}
        </Text>
      }
    >
      <Stack gap={10} px={18} py={14}>
        {children}
      </Stack>
    </Box>
  );
}

const choiceData = (choices: { key: string; label: string }[]) =>
  choices.map((choice) => ({ value: choice.key, label: choice.label }));

export function ActivityEditor({ orgId, record, page }: { orgId: string; record: string; page: Ropa }) {
  const { i18n } = useLingui();
  const client = useQueryClient();
  const navigate = useNavigate();
  const isNew = record === "new";
  const base = `/api/orgs/${encodeURIComponent(orgId)}`;
  const query = useQuery({
    queryKey: ["ropa-activity", orgId, record],
    queryFn: () => api.get<ActivityOut>(`${base}/ropa/activities/${encodeURIComponent(record)}`),
    enabled: !isNew,
  });
  const [form, setForm] = useState<ActivityIn>(EMPTY_ACTIVITY);
  const location = useLocation();
  // a new entry opens again under its id: the message comes along with the navigation
  const [message, setMessage] = useState<string>((location.state as { saved?: string } | null)?.saved ?? "");
  useEffect(() => {
    if (isNew) setForm(EMPTY_ACTIVITY);
    else if (query.data) setForm(toInput(query.data));
  }, [isNew, query.data]);

  const refresh = () => {
    client.invalidateQueries({ queryKey: ["ropa", orgId] });
    client.invalidateQueries({ queryKey: ["ropa-activity", orgId] });
  };
  const save = useMutation({
    mutationFn: () =>
      isNew
        ? api.post<Saved>(`${base}/ropa/activities`, form)
        : api.put<Saved>(`${base}/ropa/activities/${record}`, form),
    onSuccess: (saved) => {
      refresh();
      if (isNew) {
        navigate(`/ropa?record=${saved.id}`, {
          replace: true,
          state: { saved: i18n._("Activity saved as {ref}.", { ref: saved.ref }) },
        });
      } else {
        setMessage(
          saved.changed ? i18n._("{ref} saved.", { ref: saved.ref }) : i18n._("Nothing changed, so nothing was saved."),
        );
      }
    },
  });
  const decide = useMutation({
    mutationFn: (decision: "mark" | "dismiss") => api.post(`${base}/ropa/activities/${record}/sensitive`, { decision }),
    onSuccess: (_data, decision) => {
      refresh();
      setMessage(decision === "mark" ? i18n._("Marked as sensitive data.") : i18n._("Recorded as not sensitive."));
    },
  });
  const addProcessor = useMutation({
    mutationFn: (name: string) => api.post<Saved>(`${base}/ropa/activities/${record}/processors`, { name }),
    onSuccess: (saved) => {
      refresh();
      navigate(`/processors?record=${saved.id}`);
    },
  });

  if (query.error) return <LoadError error={query.error} title={i18n._("RoPA")} />;
  if (!isNew && !query.data) return <Loading />;
  const current = query.data;
  const readOnly = !page.can_edit;
  const choices = page.choices;
  const set = <K extends keyof ActivityIn>(key: K, value: ActivityIn[K]) => {
    setMessage("");
    setForm((before) => ({ ...before, [key]: value }));
  };
  const text = (key: keyof ActivityIn) => ({
    value: form[key] as string,
    onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      set(key, event.currentTarget.value as never),
    disabled: readOnly,
    maxLength: 1000,
  });

  return (
    <div data-testid="activity-editor">
      <Group justify="space-between" mb={10}>
        <div>
          <Text fz={20} fw={700}>
            {isNew ? i18n._("New activity") : `${current!.ref} · ${current!.name}`}
          </Text>
          {current && (
            <Text fz={13} c={COLORS.muted}>
              {i18n._("Last updated {when} by {who}", { when: current.updated, who: current.updated_by })}
            </Text>
          )}
        </div>
        <Button variant="default" size="xs" onClick={() => navigate("/ropa")}>
          {i18n._("Back to the list")}
        </Button>
      </Group>

      {current && current.flags.length > 0 && (
        <Alert
          color="orange"
          mb={12}
          title={i18n._("This entry probably contains sensitive data (FADP art. 5 let. c)")}
        >
          <Text fz={14} mb={6}>
            {i18n._("You decide; the choice is recorded in the journal.")}
          </Text>
          {current.flags.map((flag) => (
            <Text key={flag.category} fz={14}>
              <b>{flag.label}</b>: {flag.terms.map((term) => `“${term}”`).join(", ")}
            </Text>
          ))}
          {!readOnly && (
            <Group gap={8} mt={10}>
              <Button size="xs" onClick={() => decide.mutate("mark")} loading={decide.isPending}>
                {i18n._("Mark as sensitive")}
              </Button>
              <Button size="xs" variant="default" onClick={() => decide.mutate("dismiss")} loading={decide.isPending}>
                {i18n._("Not sensitive")}
              </Button>
            </Group>
          )}
          <Feedback error={decide.error} />
        </Alert>
      )}
      {current && current.consent_gaps.length > 0 && (
        <Alert color="blue" mb={12}>
          {i18n._("This activity is based on consent. Still to record: {fields} (section 6, {reference}).", {
            fields: current.consent_gaps.join(", "),
            reference: choices.consent_reference,
          })}
        </Alert>
      )}
      <Box collapsible title={i18n._("How to fill in an entry")}>
        <div style={{ padding: "12px 18px" }}>
          <Markdown text={choices.fiche_help} />
          <Text fz={12} c={COLORS.muted}>
            {choices.legal_references}
          </Text>
        </div>
      </Box>

      <form
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        <Part number={1} title={i18n._("Activity and purpose")} note={i18n._("FADP art. 12 para. 2 let. b")}>
          <Group grow align="start">
            <TextInput label={i18n._("Name of the activity")} required {...text("name")} style={{ flex: 3 }} />
            <Select
              label={i18n._("Status")}
              data={choiceData(choices.statuses)}
              value={form.status}
              onChange={(value) => set("status", value ?? "draft")}
              allowDeselect={false}
              disabled={readOnly}
              style={{ flex: 1 }}
            />
          </Group>
          <TextInput label={i18n._("Main purpose (FADP art. 12 para. 2 let. b)")} required {...text("purpose")} />
          <Textarea
            label={i18n._("Sub-purposes, one per line")}
            autosize
            minRows={2}
            value={form.sub_purposes.join("\n")}
            onChange={(event) => set("sub_purposes", event.currentTarget.value.split("\n"))}
            disabled={readOnly}
          />
          <Group grow align="start">
            <Select
              label={i18n._("Role in this activity")}
              data={choiceData(choices.roles)}
              value={form.role}
              onChange={(value) => set("role", value ?? "controller")}
              allowDeselect={false}
              disabled={readOnly}
            />
            <TextInput
              label={i18n._("Data controller (only for a data processor entry, art. 12 para. 3)")}
              {...text("controller_name")}
            />
          </Group>
          <TextInput
            label={i18n._("Joint data controllers, separated by commas (if any)")}
            value={form.joint_controllers.join(",")}
            onChange={(event) => set("joint_controllers", event.currentTarget.value.split(","))}
            disabled={readOnly}
          />
        </Part>

        <Part number={2} title={i18n._("People and data")} note={i18n._("FADP art. 12 para. 2 let. c and e")}>
          <MultiSelect
            label={i18n._("Categories of people")}
            data={choiceData(choices.subjects)}
            value={form.data_subjects}
            onChange={(value) => set("data_subjects", value)}
            disabled={readOnly}
            searchable
          />
          <TextInput label={i18n._("Details on the people")} {...text("data_subjects_note")} />
          <Text fz={14} fw={500}>
            {i18n._("Categories of personal data and how long they are kept")}
          </Text>
          <RowsEditor
            label={i18n._("Data categories")}
            rows={form.data_categories}
            empty={{ category: "", description: "", retention: "" }}
            onChange={(rows) => set("data_categories", rows)}
            disabled={readOnly}
            addLabel={i18n._("Add a data category")}
            columns={[
              { key: "category", label: i18n._("Category"), options: choices.data_categories, width: "34%" },
              { key: "description", label: i18n._("Description") },
              {
                key: "retention",
                label: i18n._("Retention"),
                placeholder: i18n._("Period or criteria, if possible (let. e)"),
              },
            ]}
          />
          <MultiSelect
            label={i18n._("Sensitive data (FADP art. 5 let. c)")}
            data={choiceData(choices.sensitive)}
            value={form.sensitive}
            onChange={(value) => set("sensitive", value)}
            disabled={readOnly}
          />
        </Part>

        <Part number={3} title={i18n._("Recipients")} note={i18n._("FADP art. 12 para. 2 let. d")}>
          <Text fz={13} c={COLORS.muted}>
            {i18n._(
              "Name each data processor in the description. After saving, they appear under “Data processors of this activity” at the end of this entry, linked to Processors and transfers.",
            )}
          </Text>
          <RowsEditor
            label={i18n._("Recipients")}
            rows={form.recipients}
            empty={{ type: "", detail: "" }}
            onChange={(rows) => set("recipients", rows)}
            disabled={readOnly}
            addLabel={i18n._("Add a recipient")}
            columns={[
              { key: "type", label: i18n._("Type"), options: choices.recipients, width: "40%" },
              { key: "detail", label: i18n._("Description") },
            ]}
          />
          <TextInput label={i18n._("General note on recipients (optional)")} {...text("recipients_note")} />
        </Part>

        <Part number={4} title={i18n._("Security measures")} note={i18n._("FADP art. 12 para. 2 let. f")}>
          {!current ? (
            <Text fz={14} c={COLORS.muted}>
              {i18n._(
                "Measures are recorded once for the whole organisation in Security. Save this activity first; then it shows the measures that protect it.",
              )}
            </Text>
          ) : (
            <>
              {current.protection_need && (
                <Text fz={14}>
                  {i18n._("Protection need: {level}", { level: current.protection_need })}{" "}
                  <Text span c={COLORS.muted} fz={13}>
                    ({current.protection_reason})
                  </Text>
                </Text>
              )}
              {current.measures.length ? (
                current.measures.map((measure, index) => (
                  <Group key={index} gap={8}>
                    <Text fz={14}>• {measure.text}</Text>
                    {measure.note === "to_confirm" && <StatusPill status="review">{i18n._("to confirm")}</StatusPill>}
                    {measure.note === "partly" && <StatusPill status="review">{i18n._("partly")}</StatusPill>}
                  </Group>
                ))
              ) : (
                <Text fz={14} c={COLORS.muted}>
                  {i18n._("No measure recorded in Security yet.")}
                </Text>
              )}
              <Group justify="space-between">
                <Text fz={13} c={COLORS.muted}>
                  {i18n._("Recorded once for the whole organisation in Security, not here.")}
                </Text>
                <PageLink page="security" variant="default">
                  {i18n._("Open Security")}
                </PageLink>
              </Group>
            </>
          )}
        </Part>

        <Part number={5} title={i18n._("Disclosure abroad")} note={i18n._("FADP art. 12 para. 2 let. g")}>
          <Text fz={13} c={COLORS.muted}>
            {choices.adequate_countries}
          </Text>
          <div style={{ fontSize: 13, color: COLORS.muted }}>
            <Markdown text={choices.not_adequate_help} size={13} />
          </div>
          <RowsEditor
            label={i18n._("Disclosure abroad")}
            rows={form.transfers}
            empty={{ recipient: "", country: "", safeguard: null, note: "" }}
            onChange={(rows) => set("transfers", rows)}
            disabled={readOnly}
            addLabel={i18n._("Add a country")}
            columns={[
              { key: "recipient", label: i18n._("Recipient") },
              { key: "country", label: i18n._("Country"), width: "18%" },
              { key: "safeguard", label: i18n._("Safeguard"), options: choices.safeguards, width: "30%" },
              { key: "note", label: i18n._("Note") },
            ]}
          />
          {current?.adequacy.map((row) => (
            <Text key={row.country} fz={13} c={COLORS.muted}>
              {row.country}: {row.label}. {row.note}
            </Text>
          ))}
        </Part>

        <Part number={6} title={i18n._("Consent")} note={choices.consent_reference}>
          <Text fz={13} c={COLORS.muted}>
            {i18n._(
              "If people give their consent for this activity (e.g. newsletter, photos, non-essential cookies), you must be able to show it and they must be able to withdraw it as easily as they gave it. Record where the consents are kept, not who consented: the tool keeps no list of people.",
            )}
          </Text>
          <Select
            label={i18n._("Is this activity based on consent?")}
            data={choiceData(choices.consent)}
            value={form.consent}
            onChange={(value) => set("consent", value ?? "")}
            allowDeselect={false}
            disabled={readOnly}
            w={320}
          />
          <TextInput
            label={i18n._("Where are the consents kept?")}
            placeholder={i18n._("e.g. in the newsletter tool, the cookie banner tool, signed forms in a folder")}
            {...text("consent_where")}
          />
          <Group grow align="start">
            <TextInput
              label={i18n._("How can people withdraw their consent?")}
              placeholder={i18n._("e.g. link in every newsletter, e-mail to info@...")}
              {...text("consent_withdraw")}
            />
            <TextInput
              label={i18n._("How can you show that a person consented?")}
              placeholder={i18n._("e.g. the tool keeps date and time of each sign-up")}
              {...text("consent_proof")}
            />
          </Group>
        </Part>

        <Paper withBorder radius="md" px={18} py={14} mb={14} style={{ borderColor: COLORS.border }}>
          <Group align="end" justify="space-between">
            <TextInput label={i18n._("Owner in the organisation")} {...text("owner")} w={360} />
            {!readOnly && (
              <Button type="submit" loading={save.isPending}>
                {i18n._("Save activity")}
              </Button>
            )}
          </Group>
          <Feedback error={save.error} success={message} />
        </Paper>
      </form>

      {current && (
        <Box
          title={i18n._("Data processors of this activity")}
          right={
            <Text fz={12} c={COLORS.muted}>
              {i18n._("FADP art. 9, details in Processors and transfers")}
            </Text>
          }
        >
          {current.processors.length === 0 && current.missing_processors.length === 0 && (
            <Text px={18} py={12} fz={14} c={COLORS.muted}>
              {i18n._(
                "None linked. Add a recipient of type “Data processors” in section 3 with its name, or link this activity from Processors and transfers.",
              )}
            </Text>
          )}
          {current.processors.map((processor) => (
            <Group
              key={processor.id}
              justify="space-between"
              px={18}
              py={8}
              style={{ borderTop: `1px solid ${COLORS.rowLine}` }}
            >
              <Text fz={14}>
                {processor.ref} · <b>{processor.name}</b>{" "}
                <Text span c={COLORS.muted} fz={13}>
                  {processor.country}
                </Text>
              </Text>
              <PageLink page="processors" search={`?record=${processor.id}`} variant="default">
                {i18n._("Open")}
              </PageLink>
            </Group>
          ))}
          {current.missing_processors.map((name) => (
            <Group
              key={name}
              justify="space-between"
              px={18}
              py={8}
              style={{ borderTop: `1px solid ${COLORS.rowLine}` }}
            >
              <Group gap={8}>
                <Text fz={14} fw={600}>
                  {name}
                </Text>
                <StatusPill status="review">{i18n._("not in Processors and transfers yet")}</StatusPill>
              </Group>
              {!readOnly && (
                <Button
                  size="xs"
                  variant="default"
                  loading={addProcessor.isPending}
                  onClick={() => addProcessor.mutate(name)}
                  title={i18n._("Creates the data processor, linked to this activity, and opens it.")}
                >
                  {i18n._("Add")}
                </Button>
              )}
            </Group>
          ))}
          <Feedback error={addProcessor.error} />
        </Box>
      )}
    </div>
  );
}
