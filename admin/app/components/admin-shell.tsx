"use client";

import type { ReactNode } from "react";
import { ModuleShell } from "../../src/components/module-shell";
import { modules, permissionMenu } from "../lib/admin-data";

type AdminShellProps = {
  children: ReactNode;
  title: string;
  eyebrow: string;
};

export function AdminShell({ children, title, eyebrow }: AdminShellProps) {
  return (
    <ModuleShell
      eyebrow={eyebrow}
      modules={modules}
      permissionMenu={permissionMenu}
      title={title}
    >
      {children}
    </ModuleShell>
  );
}
