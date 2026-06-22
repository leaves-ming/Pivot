"use client";

import { CheckCircle2, ClipboardCheck, Play, RefreshCw, Rocket } from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { AdminShell } from "../components/admin-shell";
import { errorMessage } from "../../src/api/client";
import {
  createDeliverySmokeRun,
  listDeliveryApplies,
  listDeliverySmokeRuns,
  listDeliveryTemplates,
  runDeliveryAction,
  validateDeliveryTemplate
} from "../../src/api/delivery";
import type {
  DeliveryApply,
  DeliveryApplyRequest,
  DeliverySmokeRun,
  DeliveryTemplate,
  TemplateValidation
} from "../../src/types/delivery";

export default function DeliveryPage() {
  const [templates, setTemplates] = useState<DeliveryTemplate[]>([]);
  const [applies, setApplies] = useState<DeliveryApply[]>([]);
  const [smokeRuns, setSmokeRuns] = useState<DeliverySmokeRun[]>([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState("");
  const [validation, setValidation] = useState<TemplateValidation | null>(null);
  const [targetTenantCode, setTargetTenantCode] = useState("");
  const [targetTenantName, setTargetTenantName] = useState("");
  const [createTenant, setCreateTenant] = useState(false);
  const [secretKey, setSecretKey] = useState("model.openai_compatible.api_key");
  const [secretMaskedValue, setSecretMaskedValue] = useState("********");
  const [identityProviderName, setIdentityProviderName] = useState("GitHub SSO");
  const [identityProviderType, setIdentityProviderType] = useState("github");
  const [identityDomain, setIdentityDomain] = useState("example.com");
  const [knowledgeSourceUri, setKnowledgeSourceUri] = useState("manual://training-handbook");
  const [knowledgeTitle, setKnowledgeTitle] = useState("Customer training handbook");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectedTemplate = useMemo(
    () => templates.find((template) => template.id === selectedTemplateId) ?? null,
    [templates, selectedTemplateId]
  );

  const latestSmoke = smokeRuns[0];
  const latestApply = applies[0];

  useEffect(() => {
    void refreshAll();
  }, []);

  async function refreshAll() {
    setBusy(true);
    setError(null);
    try {
      const [nextTemplates, nextApplies, nextSmokeRuns] = await Promise.all([
        listDeliveryTemplates(),
        listDeliveryApplies(),
        listDeliverySmokeRuns()
      ]);
      setTemplates(nextTemplates);
      setApplies(nextApplies);
      setSmokeRuns(nextSmokeRuns);
      const templateId =
        selectedTemplateId ||
        nextTemplates.find((template) => template.code === "training_app")?.id ||
        nextTemplates.find((template) => template.code === "training-app")?.id ||
        nextTemplates[0]?.id ||
        "";
      setSelectedTemplateId(templateId);
      if (templateId) {
        await validateTemplate(templateId, false);
      }
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function validateTemplate(templateId = selectedTemplateId, showNotice = true) {
    if (!templateId) {
      return;
    }
    const nextValidation = await validateDeliveryTemplate(templateId);
    setValidation(nextValidation);
    if (showNotice) {
      setNotice(nextValidation.valid ? "Template is valid" : "Template validation failed");
    }
  }

  async function runAction(kind: "dry-run" | "apply") {
    if (!selectedTemplateId) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const payload: DeliveryApplyRequest = {
        create_tenant: createTenant,
        target_tenant_code: targetTenantCode || null,
        target_tenant_name: targetTenantName || null,
        overrides: {
          secrets: [
            {
              key: secretKey,
              scope: "tenant",
              configured: secretMaskedValue.trim() !== "",
              masked_value: secretMaskedValue
            }
          ],
          identity_providers: [
            {
              provider_type: identityProviderType,
              name: identityProviderName,
              allowed_domains: identityDomain ? [identityDomain] : [],
              tenant_policy: { auto_grant_roles: ["employee"] }
            }
          ],
          knowledge_imports: [
            {
              dataset_code: "training_default",
              dataset_name: "Training Default Dataset",
              title: knowledgeTitle,
              source_uri: knowledgeSourceUri
            }
          ]
        }
      };
      const response = await runDeliveryAction(selectedTemplateId, kind, payload);
      setValidation(response.validation);
      setNotice(`${kind === "apply" ? "Apply" : "Dry-run"} ${response.apply.status}`);
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function runSmoke(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTemplateId) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const smoke = await createDeliverySmokeRun({
        template_id: selectedTemplateId,
        apply_id: latestApply?.template_id === selectedTemplateId ? latestApply.id : null
      });
      setNotice(`Smoke ${smoke.status}`);
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M6 Delivery Templates" title="Delivery">
      <>
        <section className="module-hero panel">
          <div>
            <p className="eyebrow">templates</p>
            <h2>Customer Delivery</h2>
          </div>
          <button className="primary-action eval-action" disabled={busy} onClick={() => void refreshAll()} type="button">
            <RefreshCw size={16} />
            Refresh
          </button>
        </section>

        <section className="metric-grid overview-metrics">
          <div className="metric-card neutral">
            <span>Templates</span>
            <strong>{templates.length}</strong>
          </div>
          <div className="metric-card good">
            <span>Applies</span>
            <strong>{applies.length}</strong>
          </div>
          <div className={`metric-card ${latestSmoke?.status === "failed" ? "warn" : "good"}`}>
            <span>Latest Smoke</span>
            <strong>{latestSmoke?.status ?? "-"}</strong>
          </div>
          <div className="metric-card neutral">
            <span>Checks</span>
            <strong>{selectedTemplate?.smoke_check_count ?? 0}</strong>
          </div>
        </section>

        {(notice || error) && <div className={`notice wide ${error ? "error" : ""}`}>{error ?? notice}</div>}

        <section className="delivery-grid">
          <section className="panel delivery-panel">
            <div className="form-heading">
              <ClipboardCheck size={16} />
              <h2>Template</h2>
            </div>
            <label className="field">
              Template
              <select onChange={(event) => setSelectedTemplateId(event.target.value)} value={selectedTemplateId}>
                {templates.map((template) => (
                  <option key={template.id} value={template.id}>
                    {template.code} v{template.version}
                  </option>
                ))}
              </select>
            </label>
            <div className="delivery-manifest">
              <span>{selectedTemplate?.category ?? "template"}</span>
              <strong>{selectedTemplate?.name ?? "No template"}</strong>
              <small>
                {selectedTemplate?.role_count ?? 0} roles / {selectedTemplate?.app_count ?? 0} apps
              </small>
            </div>
            <button className="primary-action" disabled={busy || !selectedTemplateId} onClick={() => void validateTemplate()} type="button">
              Validate
            </button>
          </section>

          <section className="panel delivery-panel">
            <div className="form-heading">
              <Rocket size={16} />
              <h2>Apply</h2>
            </div>
            <label className="field checkbox-field">
              <input checked={createTenant} onChange={(event) => setCreateTenant(event.target.checked)} type="checkbox" />
              Create tenant
            </label>
            <label className="field">
              Tenant code
              <input disabled={!createTenant} onChange={(event) => setTargetTenantCode(event.target.value)} value={targetTenantCode} />
            </label>
            <label className="field">
              Tenant name
              <input disabled={!createTenant} onChange={(event) => setTargetTenantName(event.target.value)} value={targetTenantName} />
            </label>
            <div className="delivery-actions">
              <button className="primary-action" disabled={busy || !selectedTemplateId} onClick={() => void runAction("dry-run")} type="button">
                Dry-run
              </button>
              <button className="primary-action" disabled={busy || !selectedTemplateId} onClick={() => void runAction("apply")} type="button">
                Apply
              </button>
            </div>
          </section>

          <section className="panel delivery-panel">
            <div className="form-heading">
              <ClipboardCheck size={16} />
              <h2>Secrets</h2>
            </div>
            <label className="field">
              Key
              <input onChange={(event) => setSecretKey(event.target.value)} value={secretKey} />
            </label>
            <label className="field">
              Masked value
              <input onChange={(event) => setSecretMaskedValue(event.target.value)} value={secretMaskedValue} />
            </label>
          </section>

          <section className="panel delivery-panel">
            <div className="form-heading">
              <ClipboardCheck size={16} />
              <h2>Identity</h2>
            </div>
            <label className="field">
              Provider
              <input onChange={(event) => setIdentityProviderType(event.target.value)} value={identityProviderType} />
            </label>
            <label className="field">
              Name
              <input onChange={(event) => setIdentityProviderName(event.target.value)} value={identityProviderName} />
            </label>
            <label className="field">
              Domain
              <input onChange={(event) => setIdentityDomain(event.target.value)} value={identityDomain} />
            </label>
          </section>

          <section className="panel delivery-panel">
            <div className="form-heading">
              <ClipboardCheck size={16} />
              <h2>Knowledge</h2>
            </div>
            <label className="field">
              Source URI
              <input onChange={(event) => setKnowledgeSourceUri(event.target.value)} value={knowledgeSourceUri} />
            </label>
            <label className="field">
              Title
              <input onChange={(event) => setKnowledgeTitle(event.target.value)} value={knowledgeTitle} />
            </label>
          </section>

          <form className="panel delivery-panel" onSubmit={runSmoke}>
            <div className="form-heading">
              <Play size={16} />
              <h2>Smoke</h2>
            </div>
            <div className="delivery-manifest">
              <span>latest apply</span>
              <strong>{latestApply?.status ?? "none"}</strong>
              <small>{latestApply?.template_code ?? "no apply run"}</small>
            </div>
            <button className="primary-action" disabled={busy || !selectedTemplateId} type="submit">
              Run Smoke
            </button>
            <div className="delivery-manifest">
              <span>validation</span>
              <strong>{validation?.valid ? "valid" : validation ? "invalid" : "pending"}</strong>
              <small>{validation?.errors[0] ?? validation?.warnings[0] ?? "schema check"}</small>
            </div>
          </form>
        </section>

        <section className="panel table-panel wide">
          <div className="table-header">
            <h2>Templates</h2>
            <span>{templates.length}</span>
          </div>
          <div className="data-table delivery-template-table">
            <div className="data-row header">
              <span>Code</span>
              <span>Category</span>
              <span>Capabilities</span>
              <span>Smoke</span>
            </div>
            {templates.map((template) => (
              <button
                className={`data-row interactive ${template.id === selectedTemplateId ? "active" : ""}`}
                key={template.id}
                onClick={() => setSelectedTemplateId(template.id)}
                type="button"
              >
                <span>
                  <strong>{template.code}</strong>
                  <small>{template.name}</small>
                </span>
                <span className="status-chip active">{template.category ?? "template"}</span>
                <span>
                  {template.role_count} roles / {template.app_count} apps
                </span>
                <span>{template.smoke_check_count} checks</span>
              </button>
            ))}
          </div>
        </section>

        <section className="panel table-panel wide">
          <div className="table-header">
            <h2>Apply History</h2>
            <span>{applies.length}</span>
          </div>
          <div className="data-table delivery-apply-table">
            <div className="data-row header">
              <span>Template</span>
              <span>Mode</span>
              <span>Status</span>
              <span>Result</span>
              <span>Created</span>
            </div>
            {applies.map((apply) => (
              <div className="data-row" key={apply.id}>
                <span>{apply.template_code}</span>
                <span>{apply.mode}</span>
                <span className={`status-chip ${apply.status}`}>{apply.status}</span>
                <span>{compactJson(apply.result)}</span>
                <span>{shortDate(apply.created_at)}</span>
              </div>
            ))}
          </div>
        </section>

        <section className="panel table-panel wide">
          <div className="table-header">
            <h2>Smoke Runs</h2>
            <span>{smokeRuns.length}</span>
          </div>
          <div className="data-table delivery-smoke-table">
            <div className="data-row header">
              <span>Template</span>
              <span>Status</span>
              <span>Summary</span>
              <span>Checks</span>
            </div>
            {smokeRuns.map((run) => (
              <div className="data-row" key={run.id}>
                <span>{run.template_code}</span>
                <span className={`status-chip ${run.status}`}>{run.status}</span>
                <span>{compactJson(run.summary)}</span>
                <span>
                  {run.checks.map((check) => (
                    <span className="delivery-check" key={check.name}>
                      <CheckCircle2 size={14} />
                      {check.name}: {check.ok ? "ok" : "fail"}
                    </span>
                  ))}
                </span>
              </div>
            ))}
          </div>
        </section>
      </>
    </AdminShell>
  );
}

function compactJson(value: unknown) {
  return JSON.stringify(value).slice(0, 180);
}

function shortDate(value: string | null) {
  if (!value) {
    return "-";
  }
  return value.replace("T", " ").slice(0, 19);
}
