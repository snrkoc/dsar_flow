/**
 * DPIA: data protection impact assessment (FADP art. 22 and 23, OPDo art. 14). Four tabs as in
 * the current app: where each activity stands, the check (is a DPIA needed?), the assessments
 * and the questions and answers. "?record=<id>" opens one assessment; "?tab=" picks the tab;
 * "?activities=1,2" preselects activities in the check.
 */
import { Alert, Button, Group, Paper, SimpleGrid, Stack, Table, Tabs, Text, UnstyledButton } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";

import { api } from "../../api";
import { Box } from "../../components/Box";
import { Feedback } from "../../components/Feedback";
import { Markdown } from "../../components/Markdown";
import { PageHeader } from "../../components/PageHeader";
import { ProgressRing } from "../../components/ProgressRing";
import { StatusPill } from "../../components/StatusPill";
import { pageTitle } from "../../labels";
import { useSession } from "../../shell/session";
import { COLORS, STATUS, type Status } from "../../theme";
import { Loading, LoadError } from "../Loading";
import { AssessmentView } from "./Assessment";
import { CheckTab } from "./Check";
import type { DpiaPage as Page, OverviewLine } from "./types";

export const STATE_TONE: Record<string, Status> = {
  not_checked: "draft",
  no_dpia: "done",
  to_start: "review",
  in_progress: "review",
  approved: "done",
  review: "todo",
};
export const STATUS_TONE: Record<string, Status> = { draft: "review", approved: "done", review_due: "todo" };
const TILE_TONE: Record<string, Status> = { open: "todo", partly: "review", done: "done" };

/** Where a line's button goes: the check with the activity chosen, or the assessment. */
export function lineTarget(line: OverviewLine): string {
  if (line.target === "dpia" && line.dpia_id) return `/dpia?record=${line.dpia_id}`;
  return `/dpia?tab=check&activities=${line.activity_id}`;
}

function Overview({ page }: { page: Page }) {
  const { i18n } = useLingui();
  const navigate = useNavigate();
  const [picked, setPicked] = useState<string | null>(null);
  if (page.lines.length === 0)
    return (
      <Alert color="blue">
        {i18n._(
          "No processing activity in the RoPA yet. Add your activities there first, or describe a planned processing in the Check tab.",
        )}
      </Alert>
    );
  const tile = page.tiles.find((t) => t.key === picked);
  const shown = tile ? page.lines.filter((line) => tile.members.includes(line.state)) : page.lines;
  const open = (line: OverviewLine) => navigate(lineTarget(line));
  return (
    <>
      <SimpleGrid cols={{ base: 1, md: 3 }} mb={14}>
        <Paper withBorder radius="md" p={14} style={{ borderColor: COLORS.border }}>
          <Stack align="center" gap={4}>
            <ProgressRing percent={page.score} />
            <Text fz={13} c={COLORS.muted} ta="center">
              {i18n._("{done} of {total} in order", { done: page.in_order, total: page.total })}
            </Text>
            <Text fz={12} c={COLORS.muted} ta="center">
              {i18n._("Activities checked with no DPIA needed, or with an approved DPIA.")}
            </Text>
          </Stack>
        </Paper>
        <Paper withBorder radius="md" p={14} style={{ borderColor: COLORS.border, gridColumn: "span 2" }}>
          <Text fw={600} mb={8}>
            {i18n._("Your next steps")}
          </Text>
          {page.next_steps.length === 0 ? (
            <Text fz={14} c={STATUS.done.fg}>
              {i18n._("Nothing open. Check again when an activity changes or a review date comes.")}
            </Text>
          ) : (
            page.next_steps.map((line, index) => (
              <Group
                key={line.activity_id}
                justify="space-between"
                wrap="nowrap"
                py={8}
                data-testid="dpia-next-step"
                style={{ borderTop: index ? `1px solid ${COLORS.rowLine}` : undefined }}
              >
                <div>
                  <Text fz={14} fw={600}>
                    {index + 1}. {line.name} <StatusPill status={STATE_TONE[line.state]}>{line.state_label}</StatusPill>
                  </Text>
                  <Text fz={13} c={COLORS.muted}>
                    {line.sentence}
                  </Text>
                </div>
                {page.can_edit && (
                  <Button size="xs" onClick={() => open(line)}>
                    {line.action}
                  </Button>
                )}
              </Group>
            ))
          )}
        </Paper>
      </SimpleGrid>
      {page.serious_gap && (
        <Alert color="red" mb={14} role="alert">
          {page.serious_gap}
        </Alert>
      )}
      <Text fw={600} mb={8}>
        {i18n._("Where your activities stand")}{" "}
        <Text span fz={13} c={COLORS.muted} fw={400}>
          · {i18n._("click a box to see its activities")}
        </Text>
      </Text>
      <SimpleGrid cols={{ base: 2, md: 4 }} mb={14}>
        {page.tiles.map((t) => (
          <UnstyledButton
            key={t.key}
            disabled={!t.count}
            aria-pressed={picked === t.key}
            onClick={() => setPicked(picked === t.key ? null : t.key)}
          >
            <Paper
              withBorder
              radius="md"
              px={18}
              py={14}
              style={{
                borderColor: picked === t.key ? COLORS.navy : COLORS.border,
                borderWidth: picked === t.key ? 2 : 1,
              }}
            >
              <Text fz={28} fw={700} lh={1.1} c={STATUS[TILE_TONE[t.state]].number}>
                {t.count}
              </Text>
              <Text fz={14} c="#3b4552" mt={2}>
                {t.title}
              </Text>
            </Paper>
          </UnstyledButton>
        ))}
      </SimpleGrid>
      <Box
        title={tile ? tile.title : i18n._("All activities")}
        right={
          <Text fz={12} c={COLORS.muted}>
            {shown.length}
          </Text>
        }
      >
        <Table verticalSpacing={8} horizontalSpacing={18}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{i18n._("Activity")}</Table.Th>
              <Table.Th>{i18n._("Status")}</Table.Th>
              <Table.Th>{i18n._("Where it stands")}</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {shown.map((line) => {
              const done = line.state === "approved" || line.state === "no_dpia";
              return (
                <Table.Tr key={line.activity_id} data-testid="dpia-line" style={{ opacity: done ? 0.7 : 1 }}>
                  <Table.Td>
                    <Text fz={14} fw={600}>
                      {line.name}
                    </Text>
                    <Text fz={12} c={COLORS.muted}>
                      {line.ref}
                      {line.draft_in_ropa ? ` · ${i18n._("draft in the RoPA")}` : ""}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    <StatusPill status={STATE_TONE[line.state]}>{line.state_label}</StatusPill>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={13}>{line.sentence}</Text>
                  </Table.Td>
                  <Table.Td>
                    {(page.can_edit || line.target === "dpia") && (
                      <Button size="xs" variant={done ? "subtle" : "default"} onClick={() => open(line)}>
                        {line.action}
                      </Button>
                    )}
                  </Table.Td>
                </Table.Tr>
              );
            })}
          </Table.Tbody>
        </Table>
      </Box>
    </>
  );
}

function Assessments({ page }: { page: Page }) {
  const { i18n } = useLingui();
  const navigate = useNavigate();
  const location = useLocation();
  const deleted = (location.state as { deleted?: string } | null)?.deleted;
  return (
    <>
      {deleted && <Feedback success={i18n._("{ref} deleted.", { ref: deleted })} />}
      <Box
        title={i18n._("Assessments")}
        right={
          <Text fz={12} c={COLORS.muted}>
            {i18n._("click a row to open it")}
          </Text>
        }
      >
        {page.assessments.length === 0 ? (
          <Text px={18} py={14} c={COLORS.muted}>
            {i18n._("No DPIA yet. Use the Check tab: when a DPIA is needed, it starts here.")}
          </Text>
        ) : (
          <Table highlightOnHover verticalSpacing={8} horizontalSpacing={18}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{i18n._("Ref")}</Table.Th>
                <Table.Th>{i18n._("Assessment")}</Table.Th>
                <Table.Th>{i18n._("Status")}</Table.Th>
                <Table.Th>{i18n._("Result")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {page.assessments.map((row) => (
                <Table.Tr
                  key={row.id}
                  data-testid="dpia-row"
                  tabIndex={0}
                  style={{ cursor: "pointer", opacity: row.status === "approved" ? 0.7 : 1 }}
                  onClick={() => navigate(`/dpia?record=${row.id}`)}
                  onKeyDown={(event) => event.key === "Enter" && navigate(`/dpia?record=${row.id}`)}
                >
                  <Table.Td>
                    <Text fz={13} c={COLORS.muted}>
                      {row.ref}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={14} fw={600}>
                      {row.title}
                    </Text>
                    <Text fz={12} c={COLORS.muted}>
                      {i18n._("version {version}", { version: row.version })}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    <StatusPill status={STATUS_TONE[row.status]}>{row.status_label}</StatusPill>
                  </Table.Td>
                  <Table.Td>
                    <Text fz={13}>{row.result_label}</Text>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Box>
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
    </>
  );
}

export function DpiaPage() {
  const { i18n } = useLingui();
  const { orgId } = useSession();
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const query = useQuery({
    queryKey: ["dpia", orgId],
    queryFn: () => api.get<Page>(`/api/orgs/${encodeURIComponent(orgId ?? "")}/dpia`),
    enabled: orgId !== null,
  });
  const title = pageTitle("dpia");
  if (query.error) return <LoadError error={query.error} title={title} />;
  if (!query.data || !orgId) return <Loading />;
  const page = query.data;
  const record = params.get("record");
  const tab = record ? "assess" : (params.get("tab") ?? "overview");
  const preselected = (params.get("activities") ?? "").split(",").filter(Boolean);
  const saved = record ? "" : ((location.state as { saved?: string } | null)?.saved ?? "");
  return (
    <>
      <PageHeader title={title} subtitle={i18n._("Data controller: {name}", { name: page.organisation })} />
      <Text fz={14} mb={14}>
        {page.intro}
      </Text>
      {saved && <Feedback success={saved} />}
      <Tabs value={tab} onChange={(value) => setParams(value ? { tab: value } : {})} keepMounted={false}>
        <Tabs.List mb={14}>
          <Tabs.Tab value="overview">{i18n._("Overview")}</Tabs.Tab>
          <Tabs.Tab value="check">{i18n._("Check: is a DPIA needed?")}</Tabs.Tab>
          <Tabs.Tab value="assess">{i18n._("Assessments")}</Tabs.Tab>
          <Tabs.Tab value="faq">{i18n._("Questions and answers")}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="overview">
          <Overview page={page} />
        </Tabs.Panel>
        <Tabs.Panel value="check">
          <CheckTab key={preselected.join(",")} orgId={orgId} page={page} preselected={preselected} />
        </Tabs.Panel>
        <Tabs.Panel value="assess">
          {record ? <AssessmentView key={record} orgId={orgId} record={record} /> : <Assessments page={page} />}
        </Tabs.Panel>
        <Tabs.Panel value="faq">
          <Faq page={page} />
        </Tabs.Panel>
      </Tabs>
    </>
  );
}
