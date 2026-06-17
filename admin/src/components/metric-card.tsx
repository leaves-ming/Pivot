import type { ReactNode } from "react";

export type MetricTone = "neutral" | "good" | "warn";

type MetricCardProps = {
  label: string;
  value: ReactNode;
  tone?: MetricTone;
};

export function MetricCard({ label, value, tone = "neutral" }: MetricCardProps) {
  return (
    <div className={`metric-card ${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
