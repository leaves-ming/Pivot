import { notFound } from "next/navigation";
import { AdminShell } from "./admin-shell";
import { getModule } from "../lib/admin-data";
import type { ModuleId } from "../lib/admin-data";
import { MetricCard } from "../../src/components/metric-card";
import { StatusChip } from "../../src/components/status-chip";
import { TablePanel } from "../../src/components/table-panel";

type ModulePageProps = {
  moduleId: ModuleId;
};

export function ModulePage({ moduleId }: ModulePageProps) {
  const module = getModule(moduleId);

  if (!module) {
    notFound();
  }

  return (
    <AdminShell eyebrow={module.category} title={module.label}>
      <section className="panel module-hero">
        <div>
          <div className="section-label">{module.owner}</div>
          <h2>{module.health}</h2>
        </div>
        <div className={`status-badge ${module.status.toLowerCase()}`}>{module.status}</div>
      </section>

      <section className="metric-grid" aria-label={`${module.label} metrics`}>
        {module.metrics.map((metric) => (
          <MetricCard key={metric.label} label={metric.label} tone={metric.tone} value={metric.value} />
        ))}
      </section>

      <section className="panel endpoint-panel">
        <div>
          <div className="section-label">Endpoint</div>
          <code>{module.endpoint}</code>
        </div>
        <div>
          <div className="section-label">Permission</div>
          <code>{module.permission}</code>
        </div>
      </section>

      <TablePanel count={module.records.length} title="Records">
        <div className="data-table">
          <div className="data-row header">
            <span>Name</span>
            <span>State</span>
            <span>Detail</span>
          </div>
          {module.records.map((record) => (
            <div className="data-row" key={`${record.name}-${record.state}`}>
              <span>{record.name}</span>
              <StatusChip status={record.state}>{record.state}</StatusChip>
              <span>{record.detail}</span>
            </div>
          ))}
        </div>
      </TablePanel>
    </AdminShell>
  );
}
