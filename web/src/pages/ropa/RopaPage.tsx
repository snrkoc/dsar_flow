/**
 * RoPA: record of processing activities (FADP art. 12, OPDo art. 24). Four tabs as in the
 * current app: activities, the check whether a record is required, the organisation's details
 * and the journal. "?record=<id>" (or "new") opens one entry; "?tab=" picks the tab.
 */
import { Button, Group, SimpleGrid, Table, Tabs, Text } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router";

import { api } from "../../api";
import { Box } from "../../components/Box";
import { CountCard } from "../../components/CountCard";
import { Feedback } from "../../components/Feedback";
import { PageHeader } from "../../components/PageHeader";
import { StatusPill } from "../../components/StatusPill";
import { pageTitle } from "../../labels";
import { useSession } from "../../shell/session";
import { COLORS, type Status } from "../../theme";
import { Loading, LoadError } from "../Loading";
import { ActivityEditor } from "./ActivityEditor";
import { DraftBox } from "./DraftBox";
import { OrganisationForm } from "./OrganisationForm";
import { RegisterCheck } from "./RegisterCheck";
import type { Ropa, Saved } from "./types";

const STATUS_TONE: Record<string, Status> = { draft: "draft", active: "done", retired: "draft" };

function Activities({ orgId, page }: { orgId: string; page: Ropa }) {
  const { i18n } = useLingui();
  const navigate = useNavigate();
  const client = useQueryClient();
  const base = `/api/orgs/${encodeURIComponent(orgId)}/ropa`;
  const example = useMutation({
    mutationFn: () => api.post<Saved>(`${base}/example`),
    onSuccess: (saved) => {
      client.invalidateQueries({ queryKey: ["ropa", orgId] });
      navigate(`/ropa?record=${saved.id}`);
    },
  });
  const sensitive = (value: string) =>
    value === "yes" ? (
      <StatusPill status="review">{i18n._("yes")}</StatusPill>
    ) : value === "to_check" ? (
      <StatusPill status="check">{i18n._("to check")}</StatusPill>
    ) : (
      <Text fz={13} c={COLORS.muted}>
        {i18n._("no")}
      </Text>
    );
  // open entries first: drafts, then active, retired last (muted)
  const order = { draft: 0, active: 1, retired: 2 } as Record<string, number>;
  const rows = [...page.activities].sort(
    (a, b) => (order[a.status] ?? 1) - (order[b.status] ?? 1) || a.ref.localeCompare(b.ref),
  );
  return (
    <>
      <Group justify="space-between" mb={12}>
        <Group gap={8}>
          <Button component="a" href={`${base}/export.xlsx`} variant="default" size="xs">
            {i18n._("Export Excel")}
          </Button>
          <Button component="a" href={`${base}/export.pdf`} variant="default" size="xs">
            {i18n._("Export PDF")}
          </Button>
        </Group>
        {page.can_edit && (
          <Group gap={8}>
            <Button
              variant="default"
              size="xs"
              onClick={() => example.mutate()}
              loading={example.isPending}
              title={i18n._("A fictional example to adapt, as in the CNIL template (tab 4).")}
            >
              {i18n._("Add an example")}
            </Button>
            <Button size="xs" onClick={() => navigate("/ropa?record=new")}>
              {i18n._("New activity")}
            </Button>
          </Group>
        )}
      </Group>
      <Feedback error={example.error} />
      <Box
        title={i18n._("Activities")}
        right={
          <Text fz={12} c={COLORS.muted}>
            {i18n._("click a row to open the entry")}
          </Text>
        }
      >
        {rows.length === 0 ? (
          <Text px={18} py={14} c={COLORS.muted}>
            {i18n._("No activity recorded yet. Start from a description below, add an example, or create a new entry.")}
          </Text>
        ) : (
          <Table highlightOnHover verticalSpacing={8} horizontalSpacing={18}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{i18n._("Ref")}</Table.Th>
                <Table.Th>{i18n._("Activity")}</Table.Th>
                <Table.Th>{i18n._("Sensitive")}</Table.Th>
                <Table.Th>{i18n._("Abroad")}</Table.Th>
                <Table.Th>{i18n._("Status")}</Table.Th>
                <Table.Th>{i18n._("Updated")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((row) => (
                <Table.Tr
                  key={row.id}
                  data-testid="activity-row"
                  tabIndex={0}
                  style={{ cursor: "pointer", opacity: row.status === "retired" ? 0.55 : 1 }}
                  onClick={() => navigate(`/ropa?record=${row.id}`)}
                  onKeyDown={(event) => event.key === "Enter" && navigate(`/ropa?record=${row.id}`)}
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
                      {row.purpose}
                    </Text>
                  </Table.Td>
                  <Table.Td>{sensitive(row.sensitive)}</Table.Td>
                  <Table.Td>
                    <Text fz={13}>{row.abroad.join(", ") || "–"}</Text>
                  </Table.Td>
                  <Table.Td>
                    <StatusPill status={STATUS_TONE[row.status] ?? "draft"}>{row.status_label}</StatusPill>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={13} c={COLORS.muted}>
                      {row.updated}
                    </Text>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Box>
      <Text fz={12} c={COLORS.muted} mb={14}>
        {i18n._(
          "The FDPIC can ask for the record during an investigation (FADP art. 49 para. 3, art. 50); these exports give a copy to send. There is no duty to send it otherwise (only federal bodies declare theirs, art. 12 para. 4).",
        )}
      </Text>
      {page.can_edit && <DraftBox orgId={orgId} open={rows.length === 0} />}
    </>
  );
}

interface JournalEntry {
  when: string;
  who: string;
  what: string;
}

function Journal({ orgId }: { orgId: string }) {
  const { i18n } = useLingui();
  const query = useQuery({
    queryKey: ["ropa-journal", orgId],
    queryFn: () => api.get<JournalEntry[]>(`/api/orgs/${encodeURIComponent(orgId)}/ropa/journal`),
  });
  if (query.error) return <LoadError error={query.error} title={i18n._("Journal")} />;
  if (!query.data) return <Loading />;
  return (
    <Box title={i18n._("Journal")}>
      <Table verticalSpacing={6} horizontalSpacing={18}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{i18n._("When")}</Table.Th>
            <Table.Th>{i18n._("Who")}</Table.Th>
            <Table.Th>{i18n._("What")}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {query.data.map((entry, index) => (
            <Table.Tr key={index}>
              <Table.Td>
                <Text fz={13} c={COLORS.muted}>
                  {entry.when.slice(0, 16).replace("T", " ")}
                </Text>
              </Table.Td>
              <Table.Td>
                <Text fz={13}>{entry.who}</Text>
              </Table.Td>
              <Table.Td>
                <Text fz={13}>{entry.what}</Text>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Box>
  );
}

export function RopaPage() {
  const { i18n } = useLingui();
  const { orgId } = useSession();
  const [params, setParams] = useSearchParams();
  const query = useQuery({
    queryKey: ["ropa", orgId],
    queryFn: () => api.get<Ropa>(`/api/orgs/${encodeURIComponent(orgId ?? "")}/ropa`),
    enabled: orgId !== null,
  });
  const title = pageTitle("ropa");
  if (query.error) return <LoadError error={query.error} title={title} />;
  if (!query.data || !orgId) return <Loading />;
  const page = query.data;
  const record = params.get("record");
  const tab = record ? "activities" : (params.get("tab") ?? (page.activities.length ? "activities" : "check"));
  return (
    <>
      <PageHeader
        title={i18n._("Record of Processing Activities (RoPA)")}
        subtitle={`${page.organisation} · ${page.org_line}`}
      />
      <SimpleGrid cols={{ base: 2, md: 5 }} mb={18}>
        <CountCard value={page.check_label} label={i18n._("Record duty")} />
        <CountCard value={page.counts.activities} label={i18n._("Activities")} status="check" />
        <CountCard value={page.counts.active} label={i18n._("Active")} status="done" />
        <CountCard
          value={page.counts.sensitive}
          label={i18n._("With sensitive data")}
          status={page.counts.sensitive ? "review" : "draft"}
        />
        <CountCard
          value={page.counts.abroad}
          label={i18n._("Disclosed abroad")}
          status={page.counts.abroad ? "review" : "draft"}
        />
      </SimpleGrid>
      <Tabs value={tab} onChange={(value) => setParams(value ? { tab: value } : {})} mb={16} keepMounted={false}>
        <Tabs.List mb={14}>
          <Tabs.Tab value="activities">{i18n._("Activities")}</Tabs.Tab>
          <Tabs.Tab value="check">{i18n._("Obligation check")}</Tabs.Tab>
          <Tabs.Tab value="organisation">{i18n._("Organisation")}</Tabs.Tab>
          <Tabs.Tab value="journal">{i18n._("Journal")}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="activities">
          {record ? (
            <ActivityEditor key={record} orgId={orgId} record={record} page={page} />
          ) : (
            <Activities orgId={orgId} page={page} />
          )}
        </Tabs.Panel>
        <Tabs.Panel value="check">
          <RegisterCheck orgId={orgId} page={page} />
        </Tabs.Panel>
        <Tabs.Panel value="organisation">
          <OrganisationForm orgId={orgId} />
        </Tabs.Panel>
        <Tabs.Panel value="journal">
          <Journal orgId={orgId} />
        </Tabs.Panel>
      </Tabs>
    </>
  );
}
