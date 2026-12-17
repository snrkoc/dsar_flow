import { Paper, Text } from "@mantine/core";

import { COLORS, STATUS, type Status } from "../theme";

/** One of the count cards at the top of a page: a big coloured number and what it counts. */
export function CountCard({ value, label, status }: { value: React.ReactNode; label: string; status?: Status }) {
  return (
    <Paper withBorder radius="md" px={18} py={14} style={{ borderColor: COLORS.border }}>
      <Text fz={28} fw={700} lh={1.1} c={status ? STATUS[status].number : COLORS.navy}>
        {value}
      </Text>
      <Text fz={14} c="#3b4552" mt={2}>
        {label}
      </Text>
    </Paper>
  );
}
