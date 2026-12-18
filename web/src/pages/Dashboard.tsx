/**
 * Dashboard: where the organisation stands, deadlines that run now, the first steps, template
 * drafts to review, one card per area and the recent activity. All numbers come from the API
 * (rules in dashboard.py and progress.py); this page only shows them.
 */
import { Alert, Button, Group, Paper, SimpleGrid, Stack, Text } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError, type Dashboard as DashboardData } from "../api";
import { Box } from "../components/Box";
import { CountCard } from "../components/CountCard";
import { OnboardingBox } from "../components/Onboarding";
import { PageHeader } from "../components/PageHeader";
import { PageLink } from "../components/PageLink";
import { ProgressRing } from "../components/ProgressRing";
import { StatusPill } from "../components/StatusPill";
import { pageTitle } from "../labels";
import { useSession } from "../shell/session";
import { COLORS, STATUS, type Status } from "../theme";
import { Loading, LoadError } from "./Loading";

/** Area status (dashboard.py) to one of the five shared status colours. */
export const AREA_STATUS: Record<string, Status> = {
  todo: "todo",
  check: "review",
  done: "done",
  soon: "draft",
};

function Urgent({ item }: { item: DashboardData["urgent"][number] }) {
  const { i18n } = useLingui();
  const tone = item.overdue ? STATUS.todo : STATUS.review;
  return (
    <Paper
      withBorder
      radius="md"
      mb={12}
      px={22}
      py={14}
      data-testid="urgent"
      style={{ borderColor: tone.bg, borderLeft: `5px solid ${tone.number}` }}
    >
      <Group justify="space-between" wrap="nowrap">
        <Group wrap="nowrap" gap={22}>
          <Text fz={24} fw={700} c={tone.number} miw={130}>
            {item.countdown}
          </Text>
          <Text fw={600}>{item.text}</Text>
        </Group>
        <PageLink page={item.page}>{i18n._("Open")}</PageLink>
      </Group>
    </Paper>
  );
}

function TemplateReview({ orgId, data }: { orgId: string; data: DashboardData }) {
  const { i18n } = useLingui();
  const client = useQueryClient();
  const review = useMutation({
    mutationFn: ({ id, decision }: { id: number; decision: "kept" | "dismissed" }) =>
      api.post(`/api/orgs/${encodeURIComponent(orgId)}/template-items/${id}`, {
        decision,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["dashboard", orgId] }),
  });
  return (
    <Box title={i18n._("Review the template drafts")}>
      <Text px={18} pt={10} fz={14} c={COLORS.muted}>
        {i18n._(
          "Keep what fits your association, change what is different, and remove what you do not do. Nothing is final until you confirm it in its page.",
        )}
      </Text>
      {review.error && (
        <Alert color="red" mx={18} mt={10}>
          {review.error instanceof ApiError ? review.error.message : String(review.error)}
        </Alert>
      )}
      {data.template_review.map((row) => (
        <Group
          key={row.id}
          justify="space-between"
          wrap="nowrap"
          px={18}
          py={10}
          style={{ borderTop: `1px solid ${COLORS.rowLine}` }}
        >
          <div>
            <Text fz={15}>{row.name}</Text>
            <Text fz={13} c={COLORS.muted}>
              {row.kind_label}
              {row.hint ? ` · ${row.hint}` : ""}
            </Text>
          </div>
          {data.can_edit && (
            <Group gap={8} wrap="nowrap">
              <Button
                size="xs"
                disabled={review.isPending}
                onClick={() => review.mutate({ id: row.id, decision: "kept" })}
              >
                {i18n._("Keep")}
              </Button>
              <PageLink page={row.page} variant="default">
                {i18n._("Change")}
              </PageLink>
              <Button
                size="xs"
                variant="default"
                disabled={review.isPending}
                onClick={() => review.mutate({ id: row.id, decision: "dismissed" })}
              >
                {i18n._("Not for us")}
              </Button>
            </Group>
          )}
        </Group>
      ))}
    </Box>
  );
}

export function Dashboard() {
  const { i18n } = useLingui();
  const { orgId } = useSession();
  const query = useQuery({
    queryKey: ["dashboard", orgId],
    queryFn: () => api.get<DashboardData>(`/api/orgs/${encodeURIComponent(orgId ?? "")}/dashboard`),
    enabled: orgId !== null,
  });
  if (query.error) return <LoadError error={query.error} title={pageTitle("dashboard")} />;
  if (!query.data || !orgId) return <Loading />;
  const data = query.data;
  const open = data.counts.todo + data.counts.check;
  return (
    <>
      <PageHeader
        title={pageTitle("dashboard")}
        subtitle={i18n._("Where {organisation} stands and what to do next.", {
          organisation: data.organisation,
        })}
      />
      <SimpleGrid cols={{ base: 2, md: 4 }} mb={18}>
        <CountCard
          value={data.urgent.length}
          label={i18n._("Urgent deadlines")}
          status={data.urgent.length ? "todo" : undefined}
        />
        <CountCard value={open} label={i18n._("To do or to check")} status={open ? "review" : "done"} />
        <CountCard value={data.counts.done} label={i18n._("In order")} status="done" />
        <CountCard
          value={`${data.percent}%`}
          label={i18n._("Overall progress")}
          status={data.percent >= 75 ? "done" : "review"}
        />
      </SimpleGrid>

      {data.urgent.map((item, index) => (
        <Urgent key={index} item={item} />
      ))}

      <Group align="stretch" gap={14} mb={14} wrap="wrap">
        <Paper
          withBorder
          radius="md"
          p={22}
          style={{
            borderColor: COLORS.border,
            flex: "1 1 260px",
            maxWidth: 360,
          }}
        >
          <Stack align="center" gap={6}>
            <ProgressRing percent={data.percent} />
            <Text fw={600}>{i18n._("Compliance progress")}</Text>
            <Text fz={14} c={COLORS.muted}>
              {i18n._("{done} of {total} areas", {
                done: data.in_order,
                total: data.counted,
              })}
            </Text>
          </Stack>
        </Paper>
        <Paper withBorder radius="md" p={22} style={{ borderColor: COLORS.border, flex: "3 1 420px" }}>
          <Text fz={13} fw={600} c={COLORS.muted} tt="uppercase">
            {i18n._("Next step")}
          </Text>
          <Text fz={18} fw={600} mt={4}>
            {data.next_step.text}
          </Text>
          {data.next_step.reason && (
            <Text fz={14} c={COLORS.muted} mt={2}>
              {data.next_step.reason}
            </Text>
          )}
          <PageLink page={data.next_step.page} mt={14} size="sm">
            {i18n._("Open")}
          </PageLink>
        </Paper>
      </Group>

      {!data.onboarding.complete && <OnboardingBox onboarding={data.onboarding} />}
      {data.template_review.length > 0 && <TemplateReview orgId={orgId} data={data} />}

      <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }} mb={14}>
        {data.areas.map((area) => (
          <Paper
            key={area.key}
            withBorder
            radius="md"
            px={20}
            py={16}
            data-testid="area"
            style={{
              borderColor: COLORS.border,
              opacity: area.status === "done" ? 0.8 : 1,
            }}
          >
            <Group justify="space-between" wrap="nowrap" mb={6}>
              <Text fw={600} fz={16}>
                {area.title}
              </Text>
              <StatusPill status={AREA_STATUS[area.status] ?? "draft"}>{area.status_label}</StatusPill>
            </Group>
            <Text fz={14} c={COLORS.muted} mb={10}>
              {area.detail}
            </Text>
            {area.status !== "done" && (
              <PageLink page={area.page} variant="light">
                {i18n._("Open")}
              </PageLink>
            )}
          </Paper>
        ))}
      </SimpleGrid>

      {data.recent.length > 0 && (
        <Box collapsible title={i18n._("Recent activity")}>
          {data.recent.map((row, index) => (
            <Group
              key={index}
              gap={14}
              px={18}
              py={8}
              wrap="nowrap"
              style={{ borderTop: `1px solid ${COLORS.rowLine}` }}
            >
              <Text fz={13} c={COLORS.muted} miw={120}>
                {row.when}
              </Text>
              <Text fz={14}>{row.what}</Text>
              {row.who && (
                <Text fz={13} c={COLORS.muted}>
                  {row.who}
                </Text>
              )}
            </Group>
          ))}
        </Box>
      )}
    </>
  );
}
