"use client";

import {
  Activity,
  AppWindow,
  BrainCircuit,
  Boxes,
  Cable,
  ChartNoAxesColumn,
  CheckCheck,
  Database,
  FlaskConical,
  GitBranch,
  Home,
  Image,
  KeyRound,
  Layers3,
  LogIn,
  PackageCheck,
  PlugZap,
  Send,
  ShieldCheck,
  Sparkles,
  Workflow
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

export type ShellModule = {
  id: string;
  label: string;
  path: string;
  category: string;
  status: string;
};

type ModuleShellProps = {
  children: ReactNode;
  title: string;
  eyebrow: string;
  modules: ShellModule[];
  permissionMenu: string[];
};

const icons: Record<string, typeof Home> = {
  home: Home,
  apps: AppWindow,
  skills: Sparkles,
  models: BrainCircuit,
  knowledge: Database,
  agents: Workflow,
  tools: PlugZap,
  mcp: Cable,
  media: Image,
  connectors: Cable,
  plugins: PackageCheck,
  triggers: GitBranch,
  evals: FlaskConical,
  traces: Activity,
  delivery: Send
};

export function ModuleShell({ children, title, eyebrow, modules, permissionMenu }: ModuleShellProps) {
  const pathname = usePathname();
  const grouped = modules.reduce<Record<string, ShellModule[]>>((groups, module) => {
    groups[module.category] = groups[module.category] ?? [];
    groups[module.category].push(module);
    return groups;
  }, {});

  return (
    <div className="admin-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-mark">
            <Layers3 size={20} aria-hidden="true" />
          </div>
          <div>
            <div className="brand-title">Pivot</div>
            <div className="brand-subtitle">AI Control Plane</div>
          </div>
        </div>

        <nav className="nav-stack" aria-label="Admin navigation">
          <Link className={pathname === "/" ? "nav-link active" : "nav-link"} href="/">
            <Home size={18} aria-hidden="true" />
            <span>Overview</span>
          </Link>

          {Object.entries(grouped).map(([category, items]) => (
            <div className="nav-group" key={category}>
              <div className="nav-group-label">{category}</div>
              {items.map((item) => {
                const Icon = icons[item.id] ?? Activity;
                const active = pathname === item.path;
                return (
                  <Link
                    className={active ? "nav-link active" : "nav-link"}
                    href={item.path}
                    key={item.id}
                  >
                    <Icon size={18} aria-hidden="true" />
                    <span>{item.label}</span>
                    <span className={`status-dot ${item.status.toLowerCase()}`} />
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
      </aside>

      <div className="content-shell">
        <header className="topbar">
          <div>
            <div className="eyebrow">{eyebrow}</div>
            <h1>{title}</h1>
          </div>
          <div className="topbar-actions">
            <div className="tenant-pill">
              <ShieldCheck size={16} aria-hidden="true" />
              <span>demo tenant</span>
            </div>
            <Link className="icon-button" href="/login" aria-label="Open login">
              <LogIn size={18} aria-hidden="true" />
            </Link>
          </div>
        </header>

        <main className="main-grid">{children}</main>

        <aside className="permission-strip">
          <div className="permission-heading">
            <KeyRound size={16} aria-hidden="true" />
            <span>Permission menu</span>
          </div>
          <div className="permission-list">
            {permissionMenu.map((permission) => (
              <span key={permission}>{permission}</span>
            ))}
          </div>
          <div className="permission-heading">
            <CheckCheck size={16} aria-hidden="true" />
            <span>Smoke status</span>
          </div>
          <div className="smoke-row">
            <ChartNoAxesColumn size={16} aria-hidden="true" />
            <span>python / npm / migration checks passing</span>
          </div>
          <div className="smoke-row">
            <Boxes size={16} aria-hidden="true" />
            <span>migrations 1-15 installed</span>
          </div>
        </aside>
      </div>
    </div>
  );
}
