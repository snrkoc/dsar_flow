import { ActionIcon, Button, Group, Select, Stack, Text, TextInput } from "@mantine/core";
import { useLingui } from "@lingui/react";

import type { Choice } from "../pages/ropa/types";
import { COLORS } from "../theme";

export interface Column<Row> {
  key: keyof Row & string;
  label: string;
  /** A choice list (Select); otherwise a text field. */
  options?: Choice[];
  width?: number | string;
  placeholder?: string;
}

/**
 * A small table of rows the person adds and removes (data categories, recipients, countries).
 * Every cell is a plain field; the API checks the values again.
 */
export function RowsEditor<Row extends object>({
  rows,
  columns,
  empty,
  onChange,
  disabled = false,
  addLabel,
  label,
}: {
  rows: Row[];
  columns: Column<Row>[];
  empty: Row;
  onChange: (rows: Row[]) => void;
  disabled?: boolean;
  addLabel: string;
  label: string;
}) {
  const { i18n } = useLingui();
  const change = (index: number, key: string, value: string | null) =>
    onChange(rows.map((row, at) => (at === index ? { ...row, [key]: value ?? "" } : row)));
  return (
    <Stack gap={6} role="group" aria-label={label}>
      {rows.length > 0 && (
        <Group gap={8} wrap="nowrap">
          {columns.map((column) => (
            <Text key={column.key} fz={12} c={COLORS.muted} style={{ flex: column.width ? `0 0 ${column.width}` : 1 }}>
              {column.label}
            </Text>
          ))}
          <div style={{ width: 28 }} />
        </Group>
      )}
      {rows.map((row, index) => (
        <Group key={index} gap={8} wrap="nowrap" align="start">
          {columns.map((column) => {
            const style = { flex: column.width ? `0 0 ${column.width}` : 1, minWidth: 0 };
            const name = `${column.label} ${index + 1}`;
            return column.options ? (
              <Select
                key={column.key}
                style={style}
                aria-label={name}
                data={column.options.map((option) => ({ value: option.key, label: option.label }))}
                value={(row[column.key] as unknown as string) || null}
                onChange={(value) => change(index, column.key, value)}
                disabled={disabled}
                allowDeselect={false}
                searchable
              />
            ) : (
              <TextInput
                key={column.key}
                style={style}
                aria-label={name}
                placeholder={column.placeholder}
                value={(row[column.key] as unknown as string) ?? ""}
                onChange={(event) => change(index, column.key, event.currentTarget.value)}
                disabled={disabled}
                maxLength={1000}
              />
            );
          })}
          <ActionIcon
            variant="subtle"
            color="gray"
            mt={6}
            aria-label={i18n._("Remove row {number}", { number: index + 1 })}
            disabled={disabled}
            onClick={() => onChange(rows.filter((_row, at) => at !== index))}
          >
            ✕
          </ActionIcon>
        </Group>
      ))}
      {!disabled && (
        <div>
          <Button size="xs" variant="subtle" onClick={() => onChange([...rows, { ...empty }])}>
            + {addLabel}
          </Button>
        </div>
      )}
    </Stack>
  );
}
