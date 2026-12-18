import { RingProgress, Text } from "@mantine/core";

import { STATUS } from "../theme";

/** The big percentage ring of the Dashboard. */
export function ProgressRing({ percent }: { percent: number }) {
  const colour = percent >= 75 ? STATUS.done.fg : percent >= 40 ? STATUS.review.number : STATUS.todo.number;
  return (
    <RingProgress
      size={180}
      thickness={14}
      roundCaps
      sections={[{ value: percent, color: colour }]}
      label={
        <Text ta="center" fz={36} fw={700}>
          {percent}%
        </Text>
      }
    />
  );
}
