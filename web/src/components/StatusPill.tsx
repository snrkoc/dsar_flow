import { STATUS, type Status } from "../theme";

/** A small coloured label for a row's status (one of the five shared status colours). */
export function StatusPill({ status, children }: { status: Status; children: React.ReactNode }) {
  const colour = STATUS[status];
  return (
    <span
      data-status={status}
      style={{
        display: "inline-block",
        borderRadius: 10,
        padding: "2px 9px",
        fontSize: 12.5,
        whiteSpace: "nowrap",
        background: colour.bg,
        color: colour.fg,
      }}
    >
      {children}
    </span>
  );
}
