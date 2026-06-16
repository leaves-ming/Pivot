import type { ReactNode } from "react";

type FormFieldProps = {
  label: string;
  compact?: boolean;
  children: ReactNode;
};

export function FormField({ label, compact = false, children }: FormFieldProps) {
  return (
    <label className={`field ${compact ? "compact-field" : ""}`}>
      <span>{label}</span>
      {children}
    </label>
  );
}
