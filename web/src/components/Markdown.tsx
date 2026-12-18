import { List, Text } from "@mantine/core";
import { Fragment } from "react";

/** **bold** pieces of one line, as React elements (never as HTML). */
function inline(text: string): React.ReactNode[] {
  // **bold** and :gray[muted] (the colour mark of the Streamlit texts)
  return text.split(/(\*\*[^*]+\*\*|:gray\[[^\]]+\])/g).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4)
      return <strong key={index}>{part.slice(2, -2)}</strong>;
    if (part.startsWith(":gray[") && part.endsWith("]"))
      return (
        <span key={index} style={{ color: "#5b6573" }}>
          {part.slice(6, -1)}
        </span>
      );
    return <Fragment key={index}>{part}</Fragment>;
  });
}

/**
 * The few Markdown forms of the fixed help texts of the core (paragraphs, "- " lists, **bold**,
 * :gray[...]),
 * drawn as React elements: no HTML is ever taken from a text.
 */
export function Markdown({ text, size = 14 }: { text: string; size?: number }) {
  // paragraphs and lists: consecutive "- " lines form one list, other lines one paragraph
  const parts: { list: boolean; lines: string[]; done?: boolean }[] = [];
  for (const block of text.split(/\n\s*\n/)) {
    for (const raw of block.split("\n")) {
      const line = raw.trim();
      if (!line) continue;
      const list = line.startsWith("- ");
      const last = parts[parts.length - 1];
      if (last && last.list === list && !last.done) last.lines.push(list ? line.slice(2) : line);
      else parts.push({ list, lines: [list ? line.slice(2) : line] });
    }
    if (parts.length) parts[parts.length - 1].done = true;
  }
  return (
    <>
      {parts.map((part, index) =>
        part.list ? (
          <List key={index} size="sm" mb={8}>
            {part.lines.map((line, row) => (
              <List.Item key={row} fz={size}>
                {inline(line)}
              </List.Item>
            ))}
          </List>
        ) : (
          <Text key={index} fz={size} mb={8}>
            {inline(part.lines.join(" "))}
          </Text>
        ),
      )}
    </>
  );
}
