import type { ReactNode } from "react";

type TablePanelProps = {
  title: string;
  count?: ReactNode;
  wide?: boolean;
  children: ReactNode;
};

export function TablePanel({ title, count, wide = false, children }: TablePanelProps) {
  return (
    <section className={`panel table-panel ${wide ? "wide" : ""}`}>
      <div className="table-header">
        <h2>{title}</h2>
        {count !== undefined ? <span>{count}</span> : null}
      </div>
      {children}
    </section>
  );
}
