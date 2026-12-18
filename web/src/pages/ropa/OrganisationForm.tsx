/** The organisation's details (name, address, role, adviser, GDPR, document language). */
import { Autocomplete, Button, Group, Paper, Radio, Select, SimpleGrid, Text, TextInput } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { api } from "../../api";
import { Feedback } from "../../components/Feedback";
import { COLORS } from "../../theme";
import { Loading, LoadError } from "../Loading";
import type { Locality, OrganisationPage } from "./types";

export function OrganisationForm({ orgId }: { orgId: string }) {
  const { i18n } = useLingui();
  const client = useQueryClient();
  const base = `/api/orgs/${encodeURIComponent(orgId)}`;
  const page = useQuery({
    queryKey: ["organisation", orgId],
    queryFn: () => api.get<OrganisationPage>(`${base}/organisation`),
  });
  const [values, setValues] = useState<Record<string, string> | null>(null);
  const [place, setPlace] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (page.data) {
      setValues(page.data.values);
      const v = page.data.values;
      setPlace(v.postcode ? `${v.postcode} ${v.town} (${v.canton})` : "");
    }
  }, [page.data]);
  const typed = place.trim();
  const places = useQuery({
    queryKey: ["localities", orgId, typed],
    queryFn: () => api.get<Locality[]>(`${base}/localities?q=${encodeURIComponent(typed)}`),
    enabled: typed.length >= 2 && !/\(\w\w\)$/.test(typed),
  });
  const save = useMutation({
    mutationFn: () => api.put(`${base}/organisation`, values),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["organisation", orgId] });
      client.invalidateQueries({ queryKey: ["ropa", orgId] });
      client.invalidateQueries({ queryKey: ["me"] });
      setMessage(i18n._("Organisation saved."));
    },
  });
  if (page.error) return <LoadError error={page.error} title={i18n._("Organisation")} />;
  if (!page.data || !values) return <Loading />;
  const data = page.data;
  const readOnly = !data.can_edit;
  const field = (key: string, label: string) => (
    <TextInput
      label={label}
      value={values[key] ?? ""}
      onChange={(event) => {
        setMessage("");
        setValues({ ...values, [key]: event.currentTarget.value });
      }}
      disabled={readOnly}
      maxLength={500}
    />
  );
  const options = (places.data ?? []).map((row) => row.label);
  return (
    <Paper withBorder radius="md" p={18} style={{ borderColor: COLORS.border }}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        <SimpleGrid cols={{ base: 1, md: 2 }} spacing={14}>
          {field("name", i18n._("Name"))}
          <Select
            label={i18n._("Legal form")}
            data={data.legal_forms.map((c) => ({ value: c.key, label: c.label }))}
            value={values.legal_form}
            onChange={(v) => setValues({ ...values, legal_form: v ?? values.legal_form })}
            allowDeselect={false}
            disabled={readOnly}
          />
        </SimpleGrid>
        <Radio.Group
          label={data.role_question}
          description={data.role_help}
          value={values.role}
          onChange={(v) => setValues({ ...values, role: v })}
          mt={14}
        >
          <Group mt={6}>
            {data.roles.map((role) => (
              <Radio key={role.key} value={role.key} label={role.label} disabled={readOnly} />
            ))}
          </Group>
        </Radio.Group>
        <SimpleGrid cols={{ base: 1, md: 2 }} spacing={14} mt={14}>
          {field("address", i18n._("Address"))}
          <Autocomplete
            label={i18n._("Postcode and town")}
            description={i18n._("Official list of Swiss localities ({source}).", { source: data.localities_source })}
            placeholder={i18n._("Type a postcode or a town")}
            value={place}
            data={options}
            disabled={readOnly}
            onChange={(text) => {
              setPlace(text);
              setMessage("");
              const row = places.data?.find((item) => item.label === text);
              if (row) setValues({ ...values, postcode: row.postcode, town: row.town, canton: row.canton });
              else if (!text.trim()) setValues({ ...values, postcode: "", town: "", canton: "" });
            }}
          />
          {field("contact_email", i18n._("Contact e-mail"))}
          {field("contact_phone", i18n._("Contact phone"))}
          {field("responsible_name", i18n._("Responsible person (e.g. president, director)"))}
          {field("uid_number", i18n._("UID number (CHE-…)"))}
          {field("adviser_name", i18n._("Data protection adviser (optional, FADP art. 10)"))}
          {field("adviser_company", i18n._("Adviser's company (if external)"))}
          {field("adviser_email", i18n._("Adviser's e-mail"))}
          {field("eu_representative", i18n._("EU representative (only if the GDPR applies and there is no EU office)"))}
          <Select
            label={i18n._("Language of documents")}
            description={i18n._(
              "Default language of the privacy notice, consent forms, letters and reports. Each document can still be made in another language.",
            )}
            data={data.languages.map((c) => ({ value: c.key, label: c.label }))}
            value={values.document_language}
            onChange={(v) => setValues({ ...values, document_language: v ?? "en" })}
            allowDeselect={false}
            disabled={readOnly}
          />
          <Select
            label={i18n._("Does the GDPR apply?")}
            description={i18n._(
              "Usually yes if the organisation is established in the EU, offers its services to people in the EU or monitors their behaviour (GDPR art. 3). A person decides.",
            )}
            data={data.answers.map((c) => ({ value: c.key, label: c.label }))}
            value={values.gdpr_applies}
            onChange={(v) => setValues({ ...values, gdpr_applies: v ?? "unsure" })}
            allowDeselect={false}
            disabled={readOnly}
          />
        </SimpleGrid>
        {readOnly ? (
          <Text fz={13} c={COLORS.muted} mt={14}>
            {i18n._("Only an Org Admin can change these details.")}
          </Text>
        ) : (
          <Button type="submit" mt={16} loading={save.isPending}>
            {i18n._("Save organisation")}
          </Button>
        )}
        <Feedback error={save.error} success={message} />
      </form>
    </Paper>
  );
}
