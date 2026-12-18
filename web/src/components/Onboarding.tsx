import { Group, Text } from "@mantine/core";
import { useLingui } from "@lingui/react";

import type { Onboarding } from "../api";
import { COLORS } from "../theme";
import { Box } from "./Box";
import { PageLink } from "./PageLink";
import { StatusPill } from "./StatusPill";

/** "Getting started": the first steps of a new organisation, done steps muted. */
export function OnboardingBox({ onboarding }: { onboarding: Onboarding }) {
  const { i18n } = useLingui();
  return (
    <Box
      title={i18n._("Getting started")}
      right={
        <Text fz={14} c={COLORS.muted}>
          {i18n._("{done} of {total} done", {
            done: onboarding.done,
            total: onboarding.total,
          })}
        </Text>
      }
    >
      {onboarding.steps.map((step) => (
        <Group
          key={step.key}
          justify="space-between"
          wrap="nowrap"
          px={18}
          py={10}
          style={{ borderTop: `1px solid ${COLORS.rowLine}` }}
        >
          <div style={{ opacity: step.done ? 0.55 : 1 }}>
            <Text fz={15}>{step.title}</Text>
            <Text fz={13} c={COLORS.muted}>
              {step.hint}
            </Text>
          </div>
          <Group gap={12} wrap="nowrap">
            {step.done ? (
              <StatusPill status="done">{i18n._("Done")}</StatusPill>
            ) : step.optional ? (
              <StatusPill status="draft">{i18n._("Optional")}</StatusPill>
            ) : (
              <StatusPill status="todo">{i18n._("To do")}</StatusPill>
            )}
            <div style={{ width: 70, textAlign: "right" }}>
              {!step.done && <PageLink page={step.page}>{i18n._("Open")}</PageLink>}
            </div>
          </Group>
        </Group>
      ))}
    </Box>
  );
}
