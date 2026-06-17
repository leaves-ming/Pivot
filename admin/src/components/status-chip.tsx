import type { ReactNode } from "react";

type StatusChipProps = {
  status: string;
  children?: ReactNode;
};

export function StatusChip({ status, children }: StatusChipProps) {
  return <span className={`status-chip ${status}`}>{children ?? status}</span>;
}
