/** A 4 x 4 heat map: severity upwards, likelihood to the right; each rated risk is a numbered dot. */
import type { Choice } from "../ropa/types";
import type { Cell } from "./types";

export const LEVEL_COLOURS: Record<string, string> = {
  low: "#dcf3e6",
  medium: "#fff1cc",
  high: "#f9a0a8",
  very_high: "#ef434f",
};

export function HeatMap({
  title,
  cells,
  after,
  likelihood,
  severity,
  axisLikelihood,
  axisSeverity,
}: {
  title: string;
  cells: Cell[];
  after: boolean;
  likelihood: Choice[];
  severity: Choice[];
  axisLikelihood: string;
  axisSeverity: string;
}) {
  const size = 56;
  const left = 96;
  const top = 30;
  const width = left + 4 * size + 10;
  const height = top + 4 * size + 58;
  const label = (choices: Choice[], value: number) => choices.find((c) => c.key === String(value))?.label ?? "";
  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      style={{ width: "100%", maxWidth: width, height: "auto" }}
      role="img"
      aria-label={title}
      fontFamily="Inter, sans-serif"
      data-testid={after ? "heatmap-after" : "heatmap-before"}
    >
      <text x={left + 2 * size} y={18} textAnchor="middle" fontSize={14} fontWeight={600} fill="#1c2430">
        {title}
      </text>
      {cells.map((cell) => {
        const x = left + (cell.likelihood - 1) * size;
        const y = top + (4 - cell.severity) * size;
        const numbers = (after ? cell.after : cell.before).slice(0, 6);
        return (
          <g key={`${cell.severity}-${cell.likelihood}`}>
            <rect
              x={x}
              y={y}
              width={size}
              height={size}
              fill={LEVEL_COLOURS[cell.level]}
              stroke="#fff"
              strokeWidth={2}
            />
            {numbers.map((number, index) => {
              const cx = x + 13 + (index % 3) * 15;
              const cy = y + 16 + Math.floor(index / 3) * 22;
              return (
                <g key={number}>
                  <circle cx={cx} cy={cy} r={8} fill="#102a4c" />
                  <text x={cx} y={cy + 4} textAnchor="middle" fontSize={10} fill="#fff">
                    {number}
                  </text>
                </g>
              );
            })}
          </g>
        );
      })}
      {[1, 2, 3, 4].map((value) => (
        <text
          key={`s${value}`}
          x={left - 6}
          y={top + (4 - value) * size + size / 2 + 4}
          textAnchor="end"
          fontSize={11}
          fill="#5b6573"
        >
          {label(severity, value)}
        </text>
      ))}
      {[1, 2, 3, 4].map((value) => (
        <text
          key={`l${value}`}
          x={left + (value - 0.5) * size}
          y={top + 4 * size + 16}
          textAnchor="middle"
          fontSize={10}
          fill="#5b6573"
        >
          {label(likelihood, value)}
        </text>
      ))}
      <text x={left + 2 * size} y={top + 4 * size + 40} textAnchor="middle" fontSize={11} fill="#5b6573">
        {axisLikelihood} →
      </text>
      <text
        x={12}
        y={top + 2 * size}
        fontSize={11}
        fill="#5b6573"
        textAnchor="middle"
        transform={`rotate(-90 12 ${top + 2 * size})`}
      >
        {axisSeverity} →
      </text>
    </svg>
  );
}
