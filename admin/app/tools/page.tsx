"use client";

import { CheckCircle2, FileJson, Play, RefreshCw, Save, ToggleLeft } from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { AdminShell } from "../components/admin-shell";
import { ADMIN_USER_ID, errorMessage } from "../../src/api/client";
import {
  createTool,
  executeRegisteredTool,
  listToolCalls,
  listTools,
  setToolEnabled,
  updateTool
} from "../../src/api/tools";
import type { SaveToolRequest, ToolCall, ToolSummary } from "../../src/types/tool";

const defaultInputSchema = {
  type: "object",
  required: ["message"],
  properties: {
    message: { type: "string" },
    tag: { type: "string" }
  }
};

const defaultOutputSchema = {
  type: "object",
  required: ["result"],
  properties: {
    result: { type: "string" },
    echo: { type: "object" }
  }
};

export default function ToolsPage() {
  const [tools, setTools] = useState<ToolSummary[]>([]);
  const [calls, setCalls] = useState<ToolCall[]>([]);
  const [selectedToolId, setSelectedToolId] = useState("");
  const [code, setCode] = useState("mock_echo");
  const [name, setName] = useState("Mock Echo");
  const [description, setDescription] = useState("Echoes input through the mock function executor.");
  const [toolType, setToolType] = useState("function");
  const [permissionCode, setPermissionCode] = useState("ai:tools:manage");
  const [riskLevel, setRiskLevel] = useState("low");
  const [approvalPolicyText, setApprovalPolicyText] = useState(JSON.stringify({ mode: "auto" }, null, 2));
  const [timeoutSeconds, setTimeoutSeconds] = useState(10);
  const [inputSchemaText, setInputSchemaText] = useState(JSON.stringify(defaultInputSchema, null, 2));
  const [outputSchemaText, setOutputSchemaText] = useState(JSON.stringify(defaultOutputSchema, null, 2));
  const [metadataText, setMetadataText] = useState(JSON.stringify({ executor: "mock_function" }, null, 2));
  const [executeInputText, setExecuteInputText] = useState(JSON.stringify({ message: "hello registry" }, null, 2));
  const [attachApproval, setAttachApproval] = useState(false);
  const [lastOutput, setLastOutput] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectedTool = useMemo(
    () => tools.find((tool) => tool.id === selectedToolId) ?? null,
    [selectedToolId, tools]
  );

  useEffect(() => {
    void refreshAll();
  }, []);

  useEffect(() => {
    if (selectedTool) {
      setCode(selectedTool.code);
      setName(selectedTool.name);
      setDescription(selectedTool.description ?? "");
      setToolType(selectedTool.tool_type);
      setPermissionCode(selectedTool.permission_code);
      setRiskLevel(selectedTool.risk_level);
      setApprovalPolicyText(JSON.stringify(selectedTool.approval_policy, null, 2));
      setTimeoutSeconds(selectedTool.timeout_seconds);
      setInputSchemaText(JSON.stringify(selectedTool.input_schema, null, 2));
      setOutputSchemaText(JSON.stringify(selectedTool.output_schema, null, 2));
      setMetadataText(JSON.stringify(selectedTool.metadata, null, 2));
      setExecuteInputText(sampleInputFor(selectedTool));
      setAttachApproval(false);
    }
  }, [selectedTool]);

  async function refreshAll() {
    setBusy(true);
    setError(null);
    try {
      const [nextTools, nextCalls] = await Promise.all([listTools(), listToolCalls()]);
      setTools(nextTools);
      setCalls(nextCalls);
      setSelectedToolId((current) => current || nextTools.find((tool) => tool.code === "mock_echo")?.id || nextTools[0]?.id || "");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function saveTool(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const payload: SaveToolRequest = {
        code,
        name,
        description,
        tool_type: toolType,
        input_schema: parseJson(inputSchemaText, "Input schema"),
        output_schema: parseJson(outputSchemaText, "Output schema"),
        permission_code: permissionCode,
        risk_level: riskLevel,
        approval_policy: parseJson(approvalPolicyText, "Approval policy"),
        timeout_seconds: timeoutSeconds,
        metadata: parseJson(metadataText, "Metadata"),
        enabled: selectedTool?.enabled ?? true
      };
      const saved = selectedTool
        ? await updateTool(selectedTool.id, payload)
        : await createTool(payload);
      setSelectedToolId(saved.id);
      setNotice(selectedTool ? "Tool updated" : "Tool created");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function toggleTool(tool: ToolSummary) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const updated = await setToolEnabled(tool.id, { enabled: !tool.enabled });
      setNotice(updated.enabled ? "Tool enabled" : "Tool disabled");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function executeTool(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTool) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const executed = await executeRegisteredTool(selectedTool.id, {
        input: parseJson(executeInputText, "Input"),
        approved_by: attachApproval ? ADMIN_USER_ID : null,
        metadata: { source: "admin_tools_page" }
      });
      setLastOutput(executed.output);
      setNotice(executed.approval_required ? "Approval required" : `Tool call ${executed.tool_call.status}`);
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M3 Tool Registry" title="Tools">
      <section className="metric-grid overview-metrics" aria-label="Tool metrics">
        <div className="metric-card neutral">
          <span>Tools</span>
          <strong>{tools.length}</strong>
        </div>
        <div className="metric-card good">
          <span>Enabled</span>
          <strong>{tools.filter((tool) => tool.enabled).length}</strong>
        </div>
        <div className="metric-card warn">
          <span>High Risk</span>
          <strong>{tools.filter((tool) => tool.risk_level === "high").length}</strong>
        </div>
        <div className="metric-card neutral">
          <span>Calls</span>
          <strong>{calls.length}</strong>
        </div>
      </section>

      {notice ? <div className="notice wide">{notice}</div> : null}
      {error ? <div className="notice error wide">{error}</div> : null}

      <section className="panel table-panel wide tool-table">
        <div className="table-header">
          <h2>Tool Registry</h2>
          <button className="icon-text-button" disabled={busy} onClick={() => void refreshAll()} type="button">
            <RefreshCw size={16} aria-hidden="true" />
          </button>
        </div>
        <div className="data-table">
          <div className="data-row header">
            <span>Tool</span>
            <span>Type</span>
            <span>Risk</span>
            <span>Permission</span>
            <span>Timeout</span>
            <span>Action</span>
          </div>
          {tools.map((tool) => (
            <div className={`data-row interactive ${tool.id === selectedToolId ? "active" : ""}`} key={tool.id}>
              <span>
                <button className="link-button" onClick={() => setSelectedToolId(tool.id)} type="button">
                  {tool.name}
                </button>
                <small>{tool.code}</small>
              </span>
              <span>{tool.tool_type}</span>
              <span className={`status-chip ${tool.risk_level}`}>{tool.risk_level}</span>
              <span>{tool.permission_code}</span>
              <span>{tool.timeout_seconds}s</span>
              <span className="inline-actions">
                <span className={`status-chip ${tool.enabled ? "active" : "draft"}`}>
                  {tool.enabled ? "enabled" : "disabled"}
                </span>
                <button className="icon-text-button" disabled={busy} onClick={() => void toggleTool(tool)} type="button">
                  <ToggleLeft size={16} aria-hidden="true" />
                </button>
              </span>
            </div>
          ))}
        </div>
      </section>

      <section className="split-grid app-admin-grid">
        <form className="knowledge-form" onSubmit={saveTool}>
          <div className="form-heading">
            <FileJson size={18} aria-hidden="true" />
            <h2>Definition</h2>
          </div>
          <div className="form-row">
            <label className="field">
              Code
              <input value={code} onChange={(event) => setCode(event.target.value)} />
            </label>
            <label className="field">
              Type
              <select value={toolType} onChange={(event) => setToolType(event.target.value)}>
                <option value="function">function</option>
                <option value="http">http</option>
                <option value="mcp">mcp</option>
                <option value="connector">connector</option>
                <option value="sandbox">sandbox</option>
                <option value="model">model</option>
                <option value="media">media</option>
              </select>
            </label>
          </div>
          <label className="field">
            Name
            <input value={name} onChange={(event) => setName(event.target.value)} />
          </label>
          <label className="field">
            Description
            <input value={description} onChange={(event) => setDescription(event.target.value)} />
          </label>
          <div className="form-row">
            <label className="field">
              Permission
              <input value={permissionCode} onChange={(event) => setPermissionCode(event.target.value)} />
            </label>
            <label className="field">
              Risk
              <select value={riskLevel} onChange={(event) => setRiskLevel(event.target.value)}>
                <option value="low">low</option>
                <option value="medium">medium</option>
                <option value="high">high</option>
              </select>
            </label>
            <label className="field compact-field">
              Timeout
              <input min={1} max={300} type="number" value={timeoutSeconds} onChange={(event) => setTimeoutSeconds(Number(event.target.value))} />
            </label>
          </div>
          <label className="field">
            Input schema
            <textarea rows={7} value={inputSchemaText} onChange={(event) => setInputSchemaText(event.target.value)} />
          </label>
          <label className="field">
            Output schema
            <textarea rows={7} value={outputSchemaText} onChange={(event) => setOutputSchemaText(event.target.value)} />
          </label>
          <label className="field">
            Approval policy
            <textarea rows={4} value={approvalPolicyText} onChange={(event) => setApprovalPolicyText(event.target.value)} />
          </label>
          <label className="field">
            Metadata
            <textarea rows={4} value={metadataText} onChange={(event) => setMetadataText(event.target.value)} />
          </label>
          <button className="secondary-action" disabled={busy} type="submit">
            <Save size={16} aria-hidden="true" />
            Save tool
          </button>
        </form>

        <form className="knowledge-form" onSubmit={executeTool}>
          <div className="form-heading">
            <Play size={18} aria-hidden="true" />
            <h2>Mock Executor</h2>
          </div>
          <label className="field">
            Tool
            <input disabled value={selectedTool?.code ?? ""} />
          </label>
          <label className="field">
            Input
            <textarea rows={8} value={executeInputText} onChange={(event) => setExecuteInputText(event.target.value)} />
          </label>
          <label className="check-field tool-approval-check">
            <input checked={attachApproval} onChange={(event) => setAttachApproval(event.target.checked)} type="checkbox" />
            <CheckCircle2 size={16} aria-hidden="true" />
            Attach approval
          </label>
          <button className="secondary-action" disabled={busy || !selectedTool} type="submit">
            <Play size={16} aria-hidden="true" />
            Execute tool
          </button>
          <pre className="json-preview">{JSON.stringify(lastOutput ?? {}, null, 2)}</pre>
        </form>
      </section>

      <section className="panel table-panel wide tool-call-table">
        <div className="table-header">
          <h2>Tool Call Audit</h2>
          <span>{calls.length}</span>
        </div>
        <div className="data-table">
          <div className="data-row header">
            <span>Call</span>
            <span>Status</span>
            <span>Risk</span>
            <span>Latency</span>
            <span>Error</span>
          </div>
          {calls.map((call) => (
            <div className="data-row" key={call.id}>
              <span>
                <strong>{call.tool_name}</strong>
                <small>{call.tool_code}</small>
              </span>
              <span className={`status-chip ${call.status}`}>{call.status}</span>
              <span>{String(call.risk_result.risk_level ?? "unknown")}</span>
              <span>{call.latency_ms === null ? "--" : `${call.latency_ms} ms`}</span>
              <span>{call.error_message ?? "--"}</span>
            </div>
          ))}
        </div>
      </section>
    </AdminShell>
  );
}

function parseJson(value: string, label: string) {
  try {
    return JSON.parse(value) as Record<string, unknown>;
  } catch {
    throw new Error(`${label} must be valid JSON`);
  }
}

function sampleInputFor(tool: ToolSummary) {
  if (tool.code === "knowledge_retrieval") {
    return JSON.stringify({ query: "password rotation" }, null, 2);
  }
  if (tool.code === "feishu_notify") {
    return JSON.stringify({ message: "Training reminder" }, null, 2);
  }
  if (tool.code === "media_generate_image") {
    return JSON.stringify(
      {
        prompt: "Training reminder banner for secure password rotation",
        size: "1024x1024",
        style: "quiet enterprise illustration"
      },
      null,
      2
    );
  }
  if (tool.code === "github_repo_search") {
    return JSON.stringify({ query: "pivot" }, null, 2);
  }
  if (tool.code === "github_read_file") {
    return JSON.stringify(
      {
        repo: "pivot/ai-agent-foundation",
        path: "README.md",
        reference: "main"
      },
      null,
      2
    );
  }
  if (tool.code === "github_write_placeholder") {
    return JSON.stringify({ operation: "create_issue", repo: "pivot/ai-agent-foundation" }, null, 2);
  }
  return JSON.stringify({ message: "hello registry" }, null, 2);
}
