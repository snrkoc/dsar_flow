/** One data processor: the service, where the data is, the contract and checks, the RoPA link. */
import {
  Alert,
  Button,
  Group,
  Modal,
  MultiSelect,
  Paper,
  Radio,
  Select,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  TextInput,
} from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { api } from "../../api";
import { Box } from "../../components/Box";
import { CountriesInput, CountryInput } from "../../components/CountryInput";
import { Feedback } from "../../components/Feedback";
import { PageLink } from "../../components/PageLink";
import { StatusPill } from "../../components/StatusPill";
import { COLORS, type Status } from "../../theme";
import { Loading, LoadError } from "../Loading";
import type { Choice, Saved } from "../ropa/types";
import { EMPTY_PROCESSOR, type ProcessorIn, type ProcessorOut, type ProcessorsPage } from "./types";

export const LEVEL_TONE: Record<string, Status> = { action: "todo", check: "review", info: "check", ok: "done" };

const data = (choices: Choice[]) => choices.map((c) => ({ value: c.key, label: c.label }));

function toInput(processor: ProcessorOut): ProcessorIn {
  const input = { ...EMPTY_PROCESSOR };
  for (const key of Object.keys(EMPTY_PROCESSOR) as (keyof ProcessorIn)[]) {
    (input as Record<string, unknown>)[key] = processor[key] ?? EMPTY_PROCESSOR[key];
  }
  return input;
}

export function ProcessorEditor({ orgId, record, page }: { orgId: string; record: string; page: ProcessorsPage }) {
  const { i18n } = useLingui();
  const client = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const isNew = record === "new";
  const base = `/api/orgs/${encodeURIComponent(orgId)}/processors`;
  const query = useQuery({
    queryKey: ["processor", orgId, record],
    queryFn: () => api.get<ProcessorOut>(`${base}/${encodeURIComponent(record)}`),
    enabled: !isNew,
  });
  const [form, setForm] = useState<ProcessorIn>(EMPTY_PROCESSOR);
  const [message, setMessage] = useState<string>((location.state as { saved?: string } | null)?.saved ?? "");
  const [confirmDelete, setConfirmDelete] = useState(false);
  useEffect(() => {
    if (isNew) setForm(EMPTY_PROCESSOR);
    else if (query.data) setForm(toInput(query.data));
  }, [isNew, query.data]);
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["processors", orgId] });
    client.invalidateQueries({ queryKey: ["processor", orgId] });
  };
  const save = useMutation({
    mutationFn: () => (isNew ? api.post<Saved>(base, form) : api.put<Saved>(`${base}/${record}`, form)),
    onSuccess: (saved) => {
      refresh();
      if (isNew)
        navigate(`/processors?record=${saved.id}`, {
          replace: true,
          state: { saved: i18n._("Data processor saved as {ref}.", { ref: saved.ref }) },
        });
      else
        setMessage(
          saved.changed ? i18n._("{ref} saved.", { ref: saved.ref }) : i18n._("Nothing changed, so nothing was saved."),
        );
    },
  });
  const signed = useMutation({
    mutationFn: () => api.post(`${base}/${record}/signed`),
    onSuccess: () => {
      refresh();
      setMessage(i18n._("Status set to Signed."));
    },
  });
  const remove = useMutation({
    mutationFn: () => api.delete(`${base}/${record}`),
    onSuccess: () => {
      refresh();
      navigate("/processors", { state: { deleted: query.data?.ref } });
    },
  });

  if (query.error) return <LoadError error={query.error} title={i18n._("Processors and transfers")} />;
  if (!isNew && !query.data) return <Loading />;
  const current = query.data;
  const readOnly = !page.can_edit;
  const choices = page.choices;
  const set = <K extends keyof ProcessorIn>(key: K, value: ProcessorIn[K]) => {
    setMessage("");
    setForm((before) => ({ ...before, [key]: value }));
  };
  const text = (key: keyof ProcessorIn) => ({
    value: form[key] as string,
    onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      set(key, event.currentTarget.value as never),
    disabled: readOnly,
  });
  const activityNames = Object.fromEntries(choices.activities.map((c) => [c.key, c.label]));

  return (
    <div data-testid="processor-editor">
      <Group justify="space-between" mb={10}>
        <div>
          <Text fz={20} fw={700}>
            {isNew ? i18n._("New data processor") : `${current!.ref} · ${current!.name}`}
          </Text>
          {current && (
            <Text fz={13} c={COLORS.muted}>
              {i18n._("Last updated {when} by {who}", { when: current.updated, who: current.updated_by })}
            </Text>
          )}
        </div>
        <Button variant="default" size="xs" onClick={() => navigate("/processors")}>
          {i18n._("Back to the list")}
        </Button>
      </Group>

      {current && (
        <Box
          title={i18n._("What is missing")}
          right={<StatusPill status={LEVEL_TONE[current.summary]}>{current.summary_label}</StatusPill>}
        >
          <Stack gap={6} px={18} py={12} data-testid="findings">
            {current.findings.length === 0 && (
              <Text fz={14}>
                <StatusPill status="done">{i18n._("In order")}</StatusPill>{" "}
                {i18n._("Nothing missing according to the rules of this tool.")}
              </Text>
            )}
            {current.findings.map((finding, index) => (
              <Group key={index} gap={8} wrap="nowrap" align="start">
                <StatusPill status={LEVEL_TONE[finding.level]}>{finding.level_label}</StatusPill>
                <Text fz={14}>
                  {finding.text}{" "}
                  <Text span fz={12} c={COLORS.muted}>
                    ({finding.reference})
                  </Text>
                </Text>
              </Group>
            ))}
            <Text fz={12} c={COLORS.muted}>
              {i18n._("Suggestions from fixed rules, not legal advice. You decide.")}
            </Text>
          </Stack>
        </Box>
      )}

      <form
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        <Box title={i18n._("1. The service")}>
          <Stack gap={10} px={18} py={14}>
            <SimpleGrid cols={{ base: 1, md: 2 }}>
              <TextInput
                label={i18n._("Name of the data processor")}
                placeholder={i18n._("e.g. Infomaniak, Microsoft, Bexio")}
                required
                maxLength={200}
                {...text("name")}
              />
              <Select
                label={i18n._("Type of service")}
                data={data(choices.service_types)}
                value={form.service_type}
                onChange={(v) => set("service_type", v ?? "other")}
                allowDeselect={false}
                disabled={readOnly}
              />
              <TextInput
                label={i18n._("What it does for you")}
                placeholder={i18n._("e.g. stores the member files")}
                maxLength={1000}
                {...text("service")}
              />
              <TextInput
                label={i18n._("Contact (optional)")}
                placeholder={i18n._("address, e-mail or web page")}
                maxLength={1000}
                {...text("contact")}
              />
            </SimpleGrid>
            <MultiSelect
              label={i18n._("Personal data it handles")}
              data={data(choices.data_categories)}
              value={form.data_categories}
              onChange={(v) => set("data_categories", v)}
              disabled={readOnly}
            />
            <TextInput
              label={i18n._("Other kind of data (describe, if you chose Other)")}
              maxLength={1000}
              {...text("data_other")}
            />
            <Radio.Group
              label={i18n._(
                "Is this data under a professional secrecy duty (doctor, psychologist, lawyer, social worker)?",
              )}
              description={i18n._(
                "FADP art. 9 para. 1 let. b: no secrecy duty may forbid the use of a data processor.",
              )}
              value={form.secrecy}
              onChange={(v) => set("secrecy", v)}
            >
              <Group mt={6}>
                {choices.answers.map((a) => (
                  <Radio key={a.key} value={a.key} label={a.label} disabled={readOnly} />
                ))}
              </Group>
            </Radio.Group>
          </Stack>
        </Box>

        <Box title={i18n._("2. Where the data is")}>
          <Stack gap={10} px={18} py={14}>
            <SimpleGrid cols={{ base: 1, md: 3 }}>
              <CountryInput
                label={i18n._("Country where the data is stored")}
                description={i18n._("Location of the servers, as stated in the contract or on the provider's website.")}
                placeholder={i18n._("Choose or type a country")}
                choices={choices.countries}
                value={form.hosting_country}
                onChange={(v) => set("hosting_country", v)}
                disabled={readOnly}
              />
              <CountryInput
                label={i18n._("Country of the provider or its parent company")}
                description={i18n._("A Swiss data centre run by a foreign group may still allow access from abroad.")}
                placeholder={i18n._("Choose or type a country")}
                choices={choices.countries}
                value={form.provider_country}
                onChange={(v) => set("provider_country", v)}
                disabled={readOnly}
              />
              <CountriesInput
                label={i18n._("Countries from which staff can access the data")}
                description={i18n._(
                  "Support, maintenance or sub-processors abroad. Leave empty if access is only from Switzerland.",
                )}
                placeholder={i18n._("e.g. support team abroad")}
                choices={choices.countries}
                value={form.access_countries}
                onChange={(v) => set("access_countries", v)}
                disabled={readOnly}
              />
            </SimpleGrid>
            <Select
              label={i18n._("Safeguard for countries without adequate protection")}
              description={i18n._(
                "Needed only if the data goes to a country that is not in OPDo annex 1 (FADP art. 16 para. 2, art. 17).",
              )}
              data={[{ value: "", label: i18n._("None needed or not known yet") }, ...data(choices.safeguards)]}
              value={form.safeguard}
              onChange={(v) => set("safeguard", v ?? "")}
              allowDeselect={false}
              disabled={readOnly}
            />
          </Stack>
        </Box>

        <Box title={i18n._("3. Contract and checks")}>
          <Stack gap={10} px={18} py={14}>
            <SimpleGrid cols={{ base: 1, md: 3 }}>
              <Select
                label={i18n._("Data processing agreement")}
                description={i18n._("FADP art. 9 para. 1: a contract or a law.")}
                data={data(choices.contract)}
                value={form.contract_status}
                onChange={(v) => set("contract_status", v ?? "missing")}
                allowDeselect={false}
                disabled={readOnly}
              />
              <TextInput type="date" label={i18n._("Date of the agreement")} {...text("contract_date")} />
              <TextInput type="date" label={i18n._("Next review")} {...text("review_date")} />
            </SimpleGrid>
            <SimpleGrid cols={{ base: 1, md: 2 }}>
              <Radio.Group
                label={i18n._("Have you checked that it keeps the data secure?")}
                description={i18n._("FADP art. 9 para. 2.")}
                value={form.security_checked}
                onChange={(v) => set("security_checked", v)}
              >
                <Group mt={6}>
                  {choices.answers.map((a) => (
                    <Radio key={a.key} value={a.key} label={a.label} disabled={readOnly} />
                  ))}
                </Group>
              </Radio.Group>
              <Select
                label={i18n._("Use of other data processors (sub-processors)")}
                description={i18n._("FADP art. 9 para. 3, OPDo art. 7.")}
                data={data(choices.sub_processors)}
                value={form.sub_processors}
                onChange={(v) => set("sub_processors", v ?? "unknown")}
                allowDeselect={false}
                disabled={readOnly}
              />
            </SimpleGrid>
          </Stack>
        </Box>

        <Box title={i18n._("4. Link to the RoPA")}>
          <Stack gap={10} px={18} py={14}>
            <MultiSelect
              label={i18n._("Processing activities that use this data processor")}
              placeholder={
                choices.activities.length ? i18n._("Choose activities") : i18n._("No activity in the RoPA yet")
              }
              data={data(choices.activities)}
              value={form.activity_ids.map(String)}
              onChange={(v) => set("activity_ids", v.map(Number))}
              disabled={readOnly}
            />
            <Textarea label={i18n._("Note (optional)")} autosize minRows={2} maxLength={2000} {...text("note")} />
          </Stack>
        </Box>

        <Paper withBorder radius="md" px={18} py={14} mb={14} style={{ borderColor: COLORS.border }}>
          <Group justify="space-between">
            {!readOnly && (
              <Button type="submit" loading={save.isPending}>
                {i18n._("Save data processor")}
              </Button>
            )}
            {!readOnly && current && (
              <Button variant="subtle" color="red" onClick={() => setConfirmDelete(true)}>
                {i18n._("Delete")}
              </Button>
            )}
          </Group>
          <Feedback error={save.error ?? signed.error ?? remove.error} success={message} />
        </Paper>
      </form>

      {current && (
        <Box title={i18n._("Data processing agreement in the Document library")}>
          <Stack gap={8} px={18} py={12}>
            <Text fz={14} c={COLORS.muted}>
              {!current.dpa
                ? i18n._(
                    "No copy stored yet. Keep the signed agreement (or the provider's online terms as PDF) in the Document library.",
                  )
                : current.dpa.waiting
                  ? i18n._("{ref} is waiting for approval.", { ref: current.dpa.ref })
                  : i18n._("{ref}, version {version}, approved on {on} by {by}.", {
                      ref: current.dpa.ref,
                      version: current.dpa.version ?? "",
                      on: current.dpa.approved_on,
                      by: current.dpa.approved_by,
                    })}
            </Text>
            {current.dpa?.suggest_signed && current.may_edit_library && !readOnly && (
              <Alert color="blue">
                <Group justify="space-between">
                  <Text fz={14}>
                    {i18n._('An approved agreement is in the Document library, but the status above is not "Signed".')}
                  </Text>
                  <Button size="xs" onClick={() => signed.mutate()} loading={signed.isPending}>
                    {i18n._("Set the status to Signed")}
                  </Button>
                </Group>
              </Alert>
            )}
            <div>
              <PageLink page="documents" variant="default">
                {i18n._("Open the Document library")}
              </PageLink>
            </div>
          </Stack>
        </Box>
      )}

      {current && current.activity_ids.length > 0 && (
        <Box title={i18n._("Used in the RoPA")}>
          {current.activity_ids
            .filter((id) => activityNames[String(id)])
            .map((id) => (
              <Group
                key={id}
                justify="space-between"
                px={18}
                py={8}
                style={{ borderTop: `1px solid ${COLORS.rowLine}` }}
              >
                <Text fz={14}>{activityNames[String(id)]}</Text>
                <PageLink page="ropa" search={`?record=${id}`} variant="default">
                  {i18n._("Open in RoPA")}
                </PageLink>
              </Group>
            ))}
        </Box>
      )}

      <Modal opened={confirmDelete} onClose={() => setConfirmDelete(false)} title={i18n._("Delete")} centered>
        <Text mb={14}>
          {i18n._("Delete {name} from the list? The journal keeps a line that it was deleted.", {
            name: current?.name ?? "",
          })}
        </Text>
        <Group justify="flex-end">
          <Button variant="default" onClick={() => setConfirmDelete(false)}>
            {i18n._("Cancel")}
          </Button>
          <Button color="red" loading={remove.isPending} onClick={() => remove.mutate()}>
            {i18n._("Delete for good")}
          </Button>
        </Group>
      </Modal>
    </div>
  );
}
