import { Collapse, Group, Paper, Text, UnstyledButton } from "@mantine/core";
import { useState } from "react";

import { COLORS } from "../theme";

interface BoxProps {
  title: string;
  right?: React.ReactNode;
  children: React.ReactNode;
  /** Collapsible boxes start closed: secondary information stays out of the way. */
  collapsible?: boolean;
  defaultOpen?: boolean;
}

/** A white box with a title bar; the main content of a page sits in these. */
export function Box({ title, right, children, collapsible = false, defaultOpen = false }: BoxProps) {
  const [open, setOpen] = useState(!collapsible || defaultOpen);
  const header = (
    <Group justify="space-between" px={18} py={12} style={{ borderBottom: open ? `1px solid #e9ecf0` : undefined }}>
      <Text fw={600} fz={15}>
        {collapsible ? (open ? "▾ " : "▸ ") : ""}
        {title}
      </Text>
      {right}
    </Group>
  );
  return (
    <Paper withBorder radius="md" mb={14} style={{ borderColor: COLORS.border, overflow: "hidden" }}>
      {collapsible ? (
        <UnstyledButton w="100%" onClick={() => setOpen((value) => !value)} aria-expanded={open}>
          {header}
        </UnstyledButton>
      ) : (
        header
      )}
      <Collapse expanded={open}>{children}</Collapse>
    </Paper>
  );
}
