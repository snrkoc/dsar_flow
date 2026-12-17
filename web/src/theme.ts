/**
 * Style option A "navy, light" (chosen by Koc on 17 December 2026; mockups in
 * project files code/restyle_v1/optionA_navy_*.png). One place for colours and sizes.
 */
import { createTheme, type MantineColorsTuple } from "@mantine/core";

export const COLORS = {
  navy: "#102a4c",
  red: "#d8202f",
  redLine: "#e0313f",
  page: "#f4f5f7",
  text: "#1c2430",
  muted: "#5b6573",
  border: "#e1e5ea",
  rowLine: "#eef0f3",
  menuText: "#d6deea",
  currentItem: "#eef2f8",
} as const;

/** The five status colours used everywhere (pills, count numbers, progress bars). */
export const STATUS = {
  todo: { bg: "#fde3e5", fg: "#b3202b", number: "#c0222e" }, // missing, to do
  review: { bg: "#fff1cc", fg: "#8a5a00", number: "#b85c00" }, // review due, decision
  check: { bg: "#e3ecfb", fg: "#1f4ea3", number: "#1f4ea3" }, // to check
  draft: { bg: "#eceef1", fg: "#4a5260", number: "#4a5260" }, // draft
  done: { bg: "#dcf3e6", fg: "#137a4b", number: "#137a4b" }, // done, approved
} as const;
export type Status = keyof typeof STATUS;

const navy: MantineColorsTuple = [
  "#eef2f8", "#d9e1ee", "#b0c1db", "#84a0c7", "#6084b6", "#4872ac", "#3a68a8", "#2b5793",
  "#102a4c", "#0b1f39",
];

const red: MantineColorsTuple = [
  "#ffe9eb", "#ffd1d5", "#f9a0a8", "#f46d78", "#ef434f", "#ed2a37", "#d8202f", "#c0222e",
  "#ab1825", "#95091c",
];

export const theme = createTheme({
  fontFamily: "Inter, system-ui, sans-serif",
  headings: { fontFamily: "Inter, system-ui, sans-serif", fontWeight: "700" },
  colors: { navy, red },
  primaryColor: "navy",
  primaryShade: 8,
  defaultRadius: "md",
  black: COLORS.text,
});
