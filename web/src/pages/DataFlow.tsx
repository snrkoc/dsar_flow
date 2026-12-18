/**
 * Data flow map: where personal data comes from and where it goes. The API places the boxes
 * and lines (dataflow.py) and gives their colours (dataflow_svg.py, one style table); this
 * page draws them as SVG, lets the user click a box and filter the map.
 */
import { Alert, Button, Group, Paper, Select, SimpleGrid, Switch, Text } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import {
  api,
  flowQuery,
  type DataFlow as FlowData,
  type FlowFilters,
  type FlowNode,
  type MapBox,
  type MapLayout,
} from "../api";
import { Box } from "../components/Box";
import { CountCard } from "../components/CountCard";
import { PageHeader } from "../components/PageHeader";
import { PageLink } from "../components/PageLink";
import { StatusPill } from "../components/StatusPill";
import { pageTitle } from "../labels";
import { useSession } from "../shell/session";
import { COLORS, STATUS, type Status } from "../theme";
import { Loading, LoadError } from "./Loading";

const LEVEL_STATUS: Record<string, Status> = {
  action: "todo",
  missing: "review",
  check: "check",
};
const INK = "#1f2937";
const MUTED = "#6b7280";

/** Cut a text so it fits about `width` pixels (same rule as dataflow_svg.fit). */
export function fit(text: string, width: number, size: number): string {
  const max = Math.max(4, Math.floor(width / (size * 0.56)));
  return text.length <= max ? text : `${text.slice(0, max - 1)}…`;
}

function MapBoxView({
  box,
  selected,
  look,
  onPick,
}: {
  box: MapBox;
  selected: boolean;
  look: MapLayout["selected_look"];
  onPick: (id: string) => void;
}) {
  const style = selected ? look : box.look;
  const pillWidth = box.pill ? box.pill.label.length * 6.4 + 16 : 0;
  return (
    <g
      role="button"
      tabIndex={0}
      aria-label={box.label}
      aria-pressed={selected}
      data-node={box.id}
      style={{ cursor: "pointer", outline: "none" }}
      onClick={() => onPick(box.id)}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onPick(box.id);
        }
      }}
    >
      <title>{box.sub ? `${box.label} (${box.sub})` : box.label}</title>
      <rect
        x={box.x}
        y={box.y}
        width={box.w}
        height={box.h}
        rx={9}
        fill={style.fill}
        stroke={style.border}
        strokeWidth={style.width}
        strokeDasharray={style.dashed ? "6 4" : undefined}
      />
      {box.pill && (
        <>
          <rect
            x={box.x + box.w - pillWidth - 8}
            y={box.y + 8}
            width={pillWidth}
            height={18}
            rx={9}
            fill={box.pill.background}
          />
          <text
            x={box.x + box.w - pillWidth / 2 - 8}
            y={box.y + 21}
            fontSize={11}
            fontWeight={600}
            fill={box.pill.ink}
            textAnchor="middle"
          >
            {box.pill.label}
          </text>
        </>
      )}
      <text x={box.x + 12} y={box.y + 23} fontSize={14} fontWeight={600} fill={INK}>
        {fit(box.label, box.w - 24 - pillWidth, 14)}
      </text>
      {box.sub && (
        <text x={box.x + 12} y={box.y + 42} fontSize={12} fill={MUTED}>
          {fit(box.sub, box.w - 24, 12)}
        </text>
      )}
    </g>
  );
}

/** The map itself: column titles, lines, then boxes (so boxes sit on top of the lines). */
export function FlowMap({
  layout,
  selected,
  onPick,
  label,
}: {
  layout: MapLayout;
  selected: string;
  onPick: (id: string) => void;
  label: string;
}) {
  return (
    <div style={{ overflowX: "auto" }}>
      <svg
        viewBox={`0 0 ${layout.width} ${layout.height}`}
        width="100%"
        role="group"
        aria-label={label}
        style={{
          fontFamily: "Inter, system-ui, sans-serif",
          minWidth: 640,
          height: "auto",
          display: "block",
        }}
      >
        {layout.columns.map((column) => (
          <g key={column.key}>
            <text x={column.x} y={18} fontSize={12.5} fontWeight={700} fill={INK}>
              {column.title.toUpperCase()}
            </text>
            <text x={column.x} y={33} fontSize={11.5} fill={MUTED}>
              {column.note}
            </text>
          </g>
        ))}
        {layout.lines.map((line, index) => (
          <path
            key={index}
            d={line.d}
            fill="none"
            stroke={line.colour}
            strokeWidth={line.width}
            strokeDasharray={line.dashed ? "6 4" : undefined}
          />
        ))}
        {layout.boxes.map((box) => (
          <MapBoxView
            key={box.id}
            box={box}
            selected={box.id === selected}
            look={layout.selected_look}
            onPick={onPick}
          />
        ))}
      </svg>
      <Group gap={18} mt={10} px={4}>
        {layout.legend.map((item) => (
          <Group key={item.label} gap={6} wrap="nowrap">
            <svg width={22} height={6} aria-hidden>
              <line
                x1={0}
                y1={3}
                x2={22}
                y2={3}
                stroke={item.colour}
                strokeWidth={3}
                strokeDasharray={item.dashed ? "6 4" : undefined}
              />
            </svg>
            <Text fz={12} c="#4b5563">
              {item.label}
            </Text>
          </Group>
        ))}
      </Group>
    </div>
  );
}

function recordSearch(record: string): string {
  return `?record=${encodeURIComponent(record)}`;
}

function Details({ node, data }: { node: FlowNode | undefined; data: FlowData }) {
  const { i18n } = useLingui();
  if (!node) return <Text c={COLORS.muted}>{i18n._("Nothing selected.")}</Text>;
  const flags = new Set(node.flags);
  const fixes = data.fixes.filter((fix) => fix.node === node.id);
  return (
    <div data-testid="details">
      <Text fz={12} c={COLORS.muted} tt="uppercase" fw={600}>
        {node.column_title}
      </Text>
      <Text fw={700} fz={17} mt={2}>
        {node.label}
      </Text>
      {node.sub && (
        <Text fz={13} c={COLORS.muted}>
          {node.sub}
        </Text>
      )}
      <Group gap={6} mt={8}>
        {flags.has("no_safeguard") ? (
          <StatusPill status="todo">{i18n._("No safeguard")}</StatusPill>
        ) : (
          flags.has("abroad") && !flags.has("safe") && <StatusPill status="review">{i18n._("Abroad")}</StatusPill>
        )}
        {flags.has("sensitive") && <StatusPill status="review">{i18n._("Sensitive data")}</StatusPill>}
        {flags.has("not_listed") && <StatusPill status="review">{i18n._("Not in processor list")}</StatusPill>}
        {flags.has("no_retention") && <StatusPill status="review">{i18n._("Retention missing")}</StatusPill>}
      </Group>
      {node.details.map(([label, value]) => (
        <div key={label} style={{ marginTop: 10 }}>
          <Text fz={12} c={COLORS.muted}>
            {label}
          </Text>
          <Text fz={14}>{value || "–"}</Text>
        </div>
      ))}
      {node.linked_title && (
        <div style={{ marginTop: 10 }}>
          <Text fz={12} c={COLORS.muted}>
            {node.linked_title}
          </Text>
          <Text fz={14}>{node.linked.join(", ") || "–"}</Text>
        </div>
      )}
      {fixes.map((fix, index) => (
        <Alert key={index} mt={12} color={fix.level === "action" ? "red" : "orange"} p="xs">
          <Text fz={13}>
            <b>{fix.level_label}.</b> {fix.text}
          </Text>
          <Text fz={12} c={COLORS.muted}>
            {fix.refs.join(" · ")}
          </Text>
        </Alert>
      ))}
      {node.link && (
        <PageLink page={node.link.page} search={recordSearch(node.link.record)} mt={14} fullWidth>
          {node.link.label}
        </PageLink>
      )}
    </div>
  );
}

export function DataFlow() {
  const { i18n } = useLingui();
  const { orgId } = useSession();
  const [filters, setFilters] = useState<Partial<FlowFilters>>({});
  const [picked, setPicked] = useState("");
  const base = `/api/orgs/${encodeURIComponent(orgId ?? "")}/data-flow`;
  const query = useQuery({
    queryKey: ["data-flow", orgId, filters],
    queryFn: () => api.get<FlowData>(base + flowQuery(filters)),
    enabled: orgId !== null,
    placeholderData: keepPreviousData,
  });
  const title = pageTitle("data-flow");
  if (query.error) return <LoadError error={query.error} title={title} />;
  if (!query.data) return <Loading />;
  const data = query.data;
  const subtitle = i18n._("Where personal data comes from and where it goes, drawn from your RoPA and processor list.");
  if (data.empty)
    return (
      <>
        <PageHeader title={title} subtitle={subtitle} />
        <Alert color="blue">
          {i18n._(
            "Nothing to draw yet. The map is drawn from the activities in your RoPA: add your first activity there.",
          )}
        </Alert>
        <PageLink page="ropa" mt={14}>
          {i18n._("Open the RoPA")}
        </PageLink>
      </>
    );
  const applied = data.applied;
  const change = (part: Partial<FlowFilters>) => setFilters({ ...applied, ...part });
  const ids = new Set(data.nodes.map((node) => node.id));
  const selected = ids.has(picked) ? picked : data.first_selected;
  const node = data.nodes.find((item) => item.id === selected);
  const download = (kind: string) => `${base}/export.${kind}${flowQuery(applied)}`;
  const counts = data.counts;
  return (
    <>
      <PageHeader title={title} subtitle={subtitle} />
      <SimpleGrid cols={{ base: 2, md: 4 }} mb={18}>
        <CountCard value={counts.activities} label={i18n._("activities on the map")} status="check" />
        <CountCard
          value={counts.no_safeguard}
          label={i18n._("flow(s) abroad without a safeguard")}
          status={counts.no_safeguard ? "todo" : "done"}
        />
        <CountCard
          value={counts.sensitive}
          label={i18n._("activity(ies) with sensitive data")}
          status={counts.sensitive ? "review" : "draft"}
        />
        <CountCard
          value={counts.to_check}
          label={i18n._("item(s) to check or fill in")}
          status={counts.to_check ? "review" : "done"}
        />
      </SimpleGrid>

      <Paper withBorder radius="md" px={18} py={12} mb={14} style={{ borderColor: COLORS.border }}>
        <Group align="end" gap={18} wrap="wrap">
          <Select
            label={i18n._("Activity")}
            w={240}
            value={applied.activity}
            allowDeselect={false}
            data={[
              { value: "", label: i18n._("All activities") },
              ...data.activities.map((a) => ({ value: a.key, label: a.label })),
            ]}
            onChange={(value) => change({ activity: value ?? "" })}
          />
          <Select
            label={i18n._("Data")}
            w={260}
            value={applied.category}
            allowDeselect={false}
            data={[
              { value: "", label: i18n._("All data categories") },
              ...data.categories.map((c) => ({ value: c.key, label: c.label })),
            ]}
            onChange={(value) => change({ category: value ?? "" })}
          />
          <Switch
            label={i18n._("Only flows abroad")}
            checked={applied.only_abroad}
            onChange={(event) => change({ only_abroad: event.currentTarget.checked })}
            mb={8}
          />
          <Switch
            label={i18n._("Only sensitive data")}
            checked={applied.only_sensitive}
            onChange={(event) => change({ only_sensitive: event.currentTarget.checked })}
            mb={8}
          />
          <Group gap={8} ml="auto" mb={2}>
            <Button
              component="a"
              href={download("pdf")}
              variant="default"
              size="xs"
              title={i18n._("The map as shown, with the list of things to fix (A4 landscape).")}
            >
              {i18n._("PDF")}
            </Button>
            <Button
              component="a"
              href={download("svg")}
              variant="default"
              size="xs"
              title={i18n._("The map as a picture, to put in a presentation or a document.")}
            >
              {i18n._("SVG")}
            </Button>
          </Group>
        </Group>
      </Paper>

      {applied.only_flagged && (
        <Alert color="blue" mb={14}>
          <Group justify="space-between">
            <Text fz={14}>
              {i18n._("Showing {shown} of {total} activities: only those with something to fix.", {
                shown: data.shown_activities,
                total: data.total_activities,
              })}
            </Text>
            <Button size="xs" variant="default" onClick={() => change({ only_flagged: false })}>
              {i18n._("Show all")}
            </Button>
          </Group>
        </Alert>
      )}

      <Group align="start" gap={14} wrap="nowrap" mb={14}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <Box
            title={i18n._("Map")}
            right={
              <Text fz={13} c={COLORS.muted}>
                {i18n._("click a box to see the details")}
              </Text>
            }
          >
            <div style={{ padding: 16, minWidth: 0 }}>
              {data.layout && data.shown_activities > 0 ? (
                <FlowMap layout={data.layout} selected={selected} onPick={setPicked} label={title} />
              ) : (
                <Text c={COLORS.muted}>{i18n._("No activity matches these filters.")}</Text>
              )}
            </div>
          </Box>
        </div>
        <Paper withBorder radius="md" p={18} w={300} style={{ borderColor: COLORS.border, flexShrink: 0 }}>
          <Details node={node} data={data} />
        </Paper>
      </Group>

      <Box
        title={i18n._("To fix before the map is complete")}
        right={
          <Text fz={13} c={COLORS.muted}>
            {i18n._("most urgent first")}
          </Text>
        }
      >
        {data.fixes.length === 0 && (
          <Text px={18} py={12} c={STATUS.done.fg}>
            {i18n._("Nothing to fix on this map.")}
          </Text>
        )}
        {data.fixes.map((fix, index) => (
          <Group
            key={index}
            justify="space-between"
            wrap="nowrap"
            px={18}
            py={10}
            data-testid="fix"
            style={{ borderTop: `1px solid ${COLORS.rowLine}` }}
          >
            <div>
              <Group gap={8} wrap="nowrap">
                <StatusPill status={LEVEL_STATUS[fix.level] ?? "check"}>{fix.level_label}</StatusPill>
                <Text fz={14}>{fix.text}</Text>
              </Group>
              <Text fz={12} c={COLORS.muted} mt={2}>
                {fix.refs.join(" · ")}
              </Text>
            </div>
            {fix.link && (
              <PageLink page={fix.link.page} search={recordSearch(fix.link.record)} variant="default">
                {fix.link.label}
              </PageLink>
            )}
          </Group>
        ))}
      </Box>
    </>
  );
}
