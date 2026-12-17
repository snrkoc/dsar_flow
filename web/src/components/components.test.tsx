import { MantineProvider } from "@mantine/core";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { theme, STATUS } from "../theme";
import { CountCard } from "./CountCard";
import { StatusPill } from "./StatusPill";

const wrap = (node: React.ReactNode) => render(<MantineProvider theme={theme}>{node}</MantineProvider>);

describe("StatusPill", () => {
  it("uses the shared status colours", () => {
    wrap(<StatusPill status="todo">To do</StatusPill>);
    const pill = screen.getByText("To do");
    expect(pill.dataset.status).toBe("todo");
    expect(pill.style.background).toBe("rgb(253, 227, 229)"); // STATUS.todo.bg
    expect(STATUS.done.fg).toBe("#137a4b");
  });
});

describe("CountCard", () => {
  it("shows the number and what it counts", () => {
    wrap(<CountCard value={2} label="Urgent deadlines" status="todo" />);
    expect(screen.getByText("2")).toBeTruthy();
    expect(screen.getByText("Urgent deadlines")).toBeTruthy();
  });
});
