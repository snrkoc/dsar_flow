import { Text, Title } from "@mantine/core";

import { COLORS } from "../theme";

/** Page title and the one sentence under it that says what the page is for. */
export function PageHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div style={{ marginBottom: 18 }}>
      <Title order={1} fz={26} mb={4}>
        {title}
      </Title>
      {subtitle && (
        <Text fz={15} c={COLORS.muted}>
          {subtitle}
        </Text>
      )}
    </div>
  );
}
