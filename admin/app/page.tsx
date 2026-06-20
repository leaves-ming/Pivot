import { AdminShell } from "./components/admin-shell";
import { dashboardStats, modules } from "./lib/admin-data";
import { MetricCard } from "../src/components/metric-card";
import { TablePanel } from "../src/components/table-panel";

export default function AdminHome() {
  return (
    <AdminShell eyebrow="M0 Console" title="Overview">
      <section className="metric-grid overview-metrics" aria-label="Overview metrics">
        {dashboardStats.map((stat) => (
          <MetricCard key={stat.label} label={stat.label} tone={stat.tone} value={stat.value} />
        ))}
      </section>

      <TablePanel count={modules.length} title="AI Modules" wide>
        <div className="data-table">
          <div className="data-row header">
            <span>Module</span>
            <span>Status</span>
            <span>Endpoint</span>
          </div>
          {modules.map((module) => (
            <div className="data-row" key={module.id}>
              <span>{module.label}</span>
              <span>{module.status}</span>
              <span>{module.endpoint}</span>
            </div>
          ))}
        </div>
      </TablePanel>
    </AdminShell>
  );
}
