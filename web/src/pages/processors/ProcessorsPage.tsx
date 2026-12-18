/**
 * Processors and transfers: data processors (FADP art. 9) and disclosures abroad (FADP art. 16
 * and 17). "?record=<id>" (or "new") opens one data processor; "?tab=" picks the tab.
 */
import { Alert, Button, Group, Paper, SimpleGrid, Table, Tabs, Text } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation, useNavigate, useSearchParams } from "react-router";

import { api } from "../../api";
import { Box } from "../../components/Box";
import { CountCard } from "../../components/CountCard";
import { Feedback } from "../../components/Feedback";
import { Markdown } from "../../components/Markdown";
import { PageHeader } from "../../components/PageHeader";
import { StatusPill } from "../../components/StatusPill";
import { pageTitle } from "../../labels";
import { useSession } from "../../shell/session";
import { COLORS } from "../../theme";
import { Loading, LoadError } from "../Loading";
import type { Saved } from "../ropa/types";
import { LEVEL_TONE, ProcessorEditor } from "./ProcessorEditor";
import type { ProcessorsPage as Page } from "./types";

function List({ orgId, page }: { orgId: string; page: Page }) {
  const { i18n } = useLingui();
  const navigate = useNavigate();
  const location = useLocation();
  const client = useQueryClient();
  const deleted = (location.state as { deleted?: string } | null)?.deleted;
  const add = useMutation({
    mutationFn: (name: string) =>
      api.post<Saved>(`/api/orgs/${encodeURIComponent(orgId)}/processors/from-ropa`, { name }),
    onSuccess: (saved, name) => {
      client.invalidateQueries({ queryKey: ["processors", orgId] });
      navigate(`/processors?record=${saved.id}`, {
        state: { saved: i18n._("{name} added. Complete its entry below.", { name }) },
      });
    },
  });
  const order = { action: 0, check: 1, ok: 2 } as Record<string, number>;
  const rows = [...page.processors].sort((a, b) => order[a.summary] - order[b.summary] || a.ref.localeCompare(b.ref));
  return (
    <>
      {deleted && <Feedback success={i18n._("{ref} deleted.", { ref: deleted })} />}
      {page.acts_as_processor && (
        <Text fz={13} c={COLORS.muted} mb={10}>
          {i18n._(
            "This list holds the data processors your organisation uses. For the data you handle for clients, they are sub-processors: each data controller must authorise them (FADP art. 9 para. 3).",
          )}
        </Text>
      )}
      <Group justify="flex-end" mb={12} mt={10}>
        {page.can_edit && (
          <Button size="xs" onClick={() => navigate("/processors?record=new")}>
            {i18n._("New data processor")}
          </Button>
        )}
      </Group>
      <Box
        title={i18n._("Data processors")}
        right={
          <Text fz={12} c={COLORS.muted}>
            {i18n._("click a row to open the entry")}
          </Text>
        }
      >
        {rows.length === 0 ? (
          <Text px={18} py={14} c={COLORS.muted}>
            {i18n._(
              "No data processor recorded yet. Think of the services you use: cloud storage, e-mail, accounting, newsletter, member software, IT support.",
            )}
          </Text>
        ) : (
          <Table highlightOnHover verticalSpacing={8} horizontalSpacing={18}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{i18n._("Ref")}</Table.Th>
                <Table.Th>{i18n._("Data processor")}</Table.Th>
                <Table.Th>{i18n._("Data stored in")}</Table.Th>
                <Table.Th>{i18n._("Abroad")}</Table.Th>
                <Table.Th>{i18n._("Contract")}</Table.Th>
                <Table.Th>{i18n._("Status")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((row) => (
                <Table.Tr
                  key={row.id}
                  data-testid="processor-row"
                  tabIndex={0}
                  style={{ cursor: "pointer", opacity: row.summary === "ok" ? 0.7 : 1 }}
                  onClick={() => navigate(`/processors?record=${row.id}`)}
                  onKeyDown={(event) => event.key === "Enter" && navigate(`/processors?record=${row.id}`)}
                >
                  <Table.Td>
                    <Text fz={13} c={COLORS.muted}>
                      {row.ref}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={14} fw={600}>
                      {row.name}
                    </Text>
                    <Text fz={12} c={COLORS.muted}>
                      {row.service}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={13}>{row.stored_in}</Text>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={13}>{row.abroad_label}</Text>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={13}>{row.contract_label}</Text>
                  </Table.Td>
                  <Table.Td>
                    <StatusPill status={LEVEL_TONE[row.summary]}>{row.summary_label}</StatusPill>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Box>
      {page.suggestions.length > 0 && (
        <Box
          title={i18n._("Found in your RoPA")}
          right={
            <Text fz={12} c={COLORS.muted}>
              {i18n._("{count} not in this list yet", { count: page.suggestions.length })}
            </Text>
          }
        >
          <Text px={18} pt={10} fz={13} c={COLORS.muted}>
            {i18n._(
              "Names given as data processors (section Recipients) or as recipients abroad (section Disclosure abroad) in your RoPA.",
            )}
          </Text>
          {page.suggestions.map((item) => (
            <Group
              key={item.name}
              justify="space-between"
              px={18}
              py={8}
              data-testid="ropa-suggestion"
              style={{ borderTop: `1px solid ${COLORS.rowLine}` }}
            >
              <Text fz={14}>
                <b>{item.name}</b>
                {item.country ? `, ${item.country}` : ""}{" "}
                <Text span fz={12} c={COLORS.muted}>
                  ({item.activities.join(", ")})
                </Text>
              </Text>
              {page.can_edit && (
                <Button
                  size="xs"
                  variant="default"
                  loading={add.isPending && add.variables === item.name}
                  onClick={() => add.mutate(item.name)}
                >
                  {i18n._("Add")}
                </Button>
              )}
            </Group>
          ))}
          <Feedback error={add.error} />
        </Box>
      )}
    </>
  );
}

function Abroad({ page }: { page: Page }) {
  const { i18n } = useLingui();
  const order = { action: 0, check: 1, info: 2 } as Record<string, number>;
  const rows = [...page.disclosures].sort((a, b) => order[a.level] - order[b.level]);
  return (
    <>
      <Text fz={14} mb={12}>
        {i18n._(
          "Every country outside Switzerland where your personal data goes, from this list and from the RoPA (section Disclosure abroad). Name these countries in your privacy notice (FADP art. 19 para. 4).",
        )}
      </Text>
      <Box title={i18n._("Disclosures abroad")}>
        {rows.length === 0 ? (
          <Text px={18} py={14} c={COLORS.muted}>
            {i18n._("No disclosure abroad recorded.")}
          </Text>
        ) : (
          <Table verticalSpacing={8} horizontalSpacing={18}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{i18n._("Status")}</Table.Th>
                <Table.Th>{i18n._("Country")}</Table.Th>
                <Table.Th>{i18n._("Recipient")}</Table.Th>
                <Table.Th>{i18n._("Source")}</Table.Th>
                <Table.Th>{i18n._("Safeguard")}</Table.Th>
                <Table.Th>{i18n._("What to do")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((row, index) => (
                <Table.Tr key={index} data-testid="disclosure" style={{ opacity: row.level === "info" ? 0.7 : 1 }}>
                  <Table.Td>
                    <StatusPill status={LEVEL_TONE[row.level]}>{row.level_label}</StatusPill>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={13}>{row.country}</Text>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={13}>{row.recipient}</Text>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={13}>{row.source}</Text>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={13}>{row.safeguard}</Text>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={13}>{row.note}</Text>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Box>
      {page.possibly_abroad.length > 0 && (
        <Alert color="orange" mb={14}>
          {i18n._(
            "Possibly abroad, to check with the provider: {names}. The data is stored in Switzerland but the provider is foreign (FDPIC 2022 view on foreign authority access).",
            { names: page.possibly_abroad.join(", ") },
          )}
        </Alert>
      )}
      <Text fz={13} c={COLORS.muted} mb={8}>
        {page.adequate_countries}
      </Text>
      <div style={{ color: COLORS.muted }}>
        <Markdown text={page.not_adequate_help} size={13} />
      </div>
    </>
  );
}

function Served({ page }: { page: Page }) {
  const { i18n } = useLingui();
  return (
    <>
      <Box title={i18n._("Data controllers we work for")}>
        {page.served.length === 0 ? (
          <Text px={18} py={14} c={COLORS.muted}>
            {i18n._(
              "No service for a data controller recorded yet. In the RoPA, add an activity with the role “Data processor” and the data controller's name (FADP art. 12 para. 3).",
            )}
          </Text>
        ) : (
          <Table verticalSpacing={8} horizontalSpacing={18}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{i18n._("Data controller")}</Table.Th>
                <Table.Th>{i18n._("Ref")}</Table.Th>
                <Table.Th>{i18n._("What we do for it")}</Table.Th>
                <Table.Th>{i18n._("Our sub-processors")}</Table.Th>
                <Table.Th>{i18n._("Countries abroad")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {page.served.map((row) => (
                <Table.Tr key={row.ref}>
                  <Table.Td>{row.controller}</Table.Td>
                  <Table.Td>{row.ref}</Table.Td>
                  <Table.Td>{row.activity}</Table.Td>
                  <Table.Td>{row.sub_processors.join(", ") || "-"}</Table.Td>
                  <Table.Td>{row.countries.join(", ") || "-"}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Box>
      <Paper withBorder radius="md" px={18} py={12} mb={14} style={{ borderColor: COLORS.border }}>
        <Markdown text={page.processor_duties} />
      </Paper>
    </>
  );
}

function Faq({ page }: { page: Page }) {
  const { i18n } = useLingui();
  return (
    <>
      <Text fz={14} mb={12}>
        {i18n._(
          "Short answers for people who look after data protection in an association or a small company. They explain the law; they are not legal advice for your case.",
        )}
      </Text>
      {page.faq.map((item) => (
        <Box key={item.question} collapsible title={item.question}>
          <div style={{ padding: "12px 18px" }}>
            <Markdown text={item.answer} />
            <Text fz={12} c={COLORS.muted}>
              {i18n._("Source: {source}", { source: item.source })}
            </Text>
          </div>
        </Box>
      ))}
      <Text fz={12} c={COLORS.muted}>
        {page.legal_references}
      </Text>
    </>
  );
}

export function ProcessorsPage() {
  const { i18n } = useLingui();
  const { orgId } = useSession();
  const [params, setParams] = useSearchParams();
  const query = useQuery({
    queryKey: ["processors", orgId],
    queryFn: () => api.get<Page>(`/api/orgs/${encodeURIComponent(orgId ?? "")}/processors`),
    enabled: orgId !== null,
  });
  const title = pageTitle("processors");
  if (query.error) return <LoadError error={query.error} title={title} />;
  if (!query.data || !orgId) return <Loading />;
  const page = query.data;
  const record = params.get("record");
  const tab = record ? "list" : (params.get("tab") ?? "list");
  return (
    <>
      <PageHeader title={title} subtitle={`${page.role_label}: ${page.organisation}`} />
      <div style={{ marginBottom: 14 }}>
        <Markdown text={page.intro} />
      </div>
      <SimpleGrid cols={{ base: 2, md: 4 }} mb={18}>
        <CountCard value={page.counts.processors} label={i18n._("Data processors")} status="check" />
        <CountCard
          value={page.counts.without_contract}
          label={i18n._("Without contract")}
          status={page.counts.without_contract ? "todo" : "done"}
        />
        <CountCard
          value={page.counts.abroad}
          label={i18n._("Data abroad")}
          status={page.counts.abroad ? "review" : "draft"}
        />
        <CountCard
          value={page.counts.action}
          label={i18n._("Action needed")}
          status={page.counts.action ? "todo" : "done"}
        />
      </SimpleGrid>
      <Tabs value={tab} onChange={(value) => setParams(value ? { tab: value } : {})} keepMounted={false}>
        <Tabs.List mb={14}>
          <Tabs.Tab value="list">{i18n._("Data processors")}</Tabs.Tab>
          {page.acts_as_processor && <Tabs.Tab value="served">{i18n._("Data controllers we work for")}</Tabs.Tab>}
          <Tabs.Tab value="abroad">{i18n._("Disclosures abroad")}</Tabs.Tab>
          <Tabs.Tab value="faq">{i18n._("Questions and answers")}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="list">
          {record ? (
            <ProcessorEditor key={record} orgId={orgId} record={record} page={page} />
          ) : (
            <List orgId={orgId} page={page} />
          )}
        </Tabs.Panel>
        {page.acts_as_processor && (
          <Tabs.Panel value="served">
            <Served page={page} />
          </Tabs.Panel>
        )}
        <Tabs.Panel value="abroad">
          <Abroad page={page} />
        </Tabs.Panel>
        <Tabs.Panel value="faq">
          <Faq page={page} />
        </Tabs.Panel>
      </Tabs>
    </>
  );
}
