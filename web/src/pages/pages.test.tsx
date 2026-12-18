import { render, screen, fireEvent } from "@testing-library/react";
import { MantineProvider } from "@mantine/core";
import { describe, expect, it, vi } from "vitest";

import { flowQuery, type MapLayout } from "../api";
import { theme } from "../theme";
import { fit, FlowMap } from "./DataFlow";

const look = { fill: "#fff", border: "#ccc", width: 1, dashed: false };
const layout: MapLayout = {
  width: 500,
  height: 120,
  columns: [{ key: "people", title: "People", note: "whose data", x: 0, w: 200 }],
  boxes: [
    {
      id: "people:a",
      x: 0,
      y: 50,
      w: 200,
      h: 54,
      label: "Members",
      sub: "Identity",
      look,
      pill: null,
    },
    {
      id: "processor:1",
      x: 260,
      y: 50,
      w: 200,
      h: 54,
      label: "Mailchimp",
      sub: "India",
      look,
      pill: { label: "No safeguard", background: "#fee", ink: "#c00" },
    },
  ],
  lines: [
    {
      d: "M200,77 C230,77 230,77 260,77",
      colour: "#dc2626",
      width: 2,
      dashed: true,
    },
  ],
  legend: [{ colour: "#dc2626", dashed: true, label: "abroad, no safeguard" }],
  selected_look: { fill: "#eef", border: "#1d4ed8", width: 2.5, dashed: false },
};

describe("data flow map", () => {
  it("draws boxes, lines and the legend, and reports a click", () => {
    const onPick = vi.fn();
    const { container } = render(
      <MantineProvider theme={theme}>
        <FlowMap layout={layout} selected="processor:1" onPick={onPick} label="Data flow map" />
      </MantineProvider>,
    );
    expect(container.querySelectorAll("path")[0].getAttribute("stroke-dasharray")).toBe("6 4");
    expect(screen.getByText("No safeguard")).toBeTruthy();
    expect(screen.getByText("abroad, no safeguard")).toBeTruthy();
    const selected = container.querySelector('[data-node="processor:1"] rect');
    expect(selected?.getAttribute("stroke")).toBe("#1d4ed8"); // the selected look
    fireEvent.click(screen.getByRole("button", { name: "Members" }));
    expect(onPick).toHaveBeenCalledWith("people:a");
    fireEvent.keyDown(screen.getByRole("button", { name: "Mailchimp" }), {
      key: "Enter",
    });
    expect(onPick).toHaveBeenCalledWith("processor:1");
  });

  it("cuts long labels and builds the filter query", () => {
    expect(fit("Short", 200, 14)).toBe("Short");
    expect(fit("A very long activity name that does not fit", 80, 14).endsWith("…")).toBe(true);
    expect(flowQuery({})).toBe("");
    expect(flowQuery({ activity: "activity:1", category: "", only_abroad: true })).toBe(
      "?activity=activity%3A1&only_abroad=true",
    );
  });
});

describe("Markdown", () => {
  it("draws bold, paragraphs and lists, never HTML", async () => {
    const { Markdown } = await import("../components/Markdown");
    const { container } = render(
      <MantineProvider theme={theme}>
        <Markdown text={"**Title** first line\nsame paragraph:\n- one\n- two <b>x</b>\n\nNext"} />
      </MantineProvider>,
    );
    expect(container.querySelector("strong")?.textContent).toBe("Title");
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.querySelector("b")).toBeNull();
    expect(screen.getByText("two <b>x</b>")).toBeTruthy();
    expect(screen.getByText("Next")).toBeTruthy();
  });
});
