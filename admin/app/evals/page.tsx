"use client";

import { CheckCircle2, Download, FilePlus2, Play, RefreshCw, Save, XCircle } from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { AdminShell } from "../components/admin-shell";
import { errorMessage } from "../../src/api/client";
import {
  createEvalCase,
  createEvalCaseFromFeedback,
  createEvalDataset,
  exportEvalRun,
  getEvalRun,
  listEvalCases,
  listEvalDatasets,
  listEvalRuns,
  listEvalTrends,
  reviewEvalCase,
  runEval as runEvalDataset
} from "../../src/api/evals";
import type { EvalCase, EvalDataset, EvalResult, EvalRun, EvalTrend } from "../../src/types/eval";

const caseTypes = ["rag_qa", "retrieval", "rerank", "intent", "tool", "react", "security"];

const defaultInput = {
  input: "培训制度的主要要求是什么？"
};

const defaultExpected = {
  intent: "rag"
};

export default function EvalsPage() {
  const [datasets, setDatasets] = useState<EvalDataset[]>([]);
  const [cases, setCases] = useState<EvalCase[]>([]);
  const [runs, setRuns] = useState<EvalRun[]>([]);
  const [results, setResults] = useState<EvalResult[]>([]);
  const [trends, setTrends] = useState<EvalTrend[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [selectedRunId, setSelectedRunId] = useState("");
  const [datasetCode, setDatasetCode] = useState("training_smoke");
  const [datasetName, setDatasetName] = useState("Training Smoke Eval");
  const [datasetDescription, setDatasetDescription] = useState("POC regression set");
  const [caseType, setCaseType] = useState("intent");
  const [caseInput, setCaseInput] = useState(JSON.stringify(defaultInput, null, 2));
  const [caseExpected, setCaseExpected] = useState(JSON.stringify(defaultExpected, null, 2));
  const [caseMetadata, setCaseMetadata] = useState(JSON.stringify({ source: "admin" }, null, 2));
  const [feedbackId, setFeedbackId] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectedDataset = useMemo(
    () => datasets.find((dataset) => dataset.id === selectedDatasetId) ?? null,
    [datasets, selectedDatasetId]
  );

  const selectedRun = useMemo(
    () => runs.find((run) => run.id === selectedRunId) ?? null,
    [runs, selectedRunId]
  );

  const aggregate = useMemo(() => {
    const latest = runs[0];
    const average = Number(latest?.summary?.average_score ?? 0);
    return {
      datasets: datasets.length,
      cases: datasets.reduce((sum, dataset) => sum + dataset.case_count, 0),
      runs: runs.length,
      score: Number.isFinite(average) ? `${Math.round(average * 100)}%` : "0%"
    };
  }, [datasets, runs]);

  useEffect(() => {
    void refreshAll();
  }, []);

  useEffect(() => {
    if (selectedDatasetId) {
      void refreshCases(selectedDatasetId);
    }
  }, [selectedDatasetId]);

  useEffect(() => {
    if (selectedRunId) {
      void refreshResults(selectedRunId);
    }
  }, [selectedRunId]);

  async function refreshAll() {
    setBusy(true);
    setError(null);
    try {
      const [nextDatasets, nextRuns] = await Promise.all([
        listEvalDatasets(),
        listEvalRuns()
      ]);
      setDatasets(nextDatasets);
      setRuns(nextRuns);
      const datasetId = selectedDatasetId || nextDatasets.find((dataset) => dataset.code === "training_smoke")?.id || nextDatasets[0]?.id || "";
      setSelectedDatasetId(datasetId);
      if (datasetId) {
        await refreshCases(datasetId);
      }
      const runId = selectedRunId || nextRuns[0]?.id || "";
      setSelectedRunId(runId);
      if (runId) {
        await refreshResults(runId);
      }
      await refreshTrends(datasetId);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function refreshCases(datasetId: string) {
    if (!datasetId) {
      setCases([]);
      return;
    }
    const nextCases = await listEvalCases(datasetId);
    setCases(nextCases);
  }

  async function refreshResults(runId: string) {
    if (!runId) {
      setResults([]);
      return;
    }
    const detail = await getEvalRun(runId);
    setResults(detail.results);
  }

  async function refreshTrends(datasetId = selectedDatasetId) {
    const nextTrends = await listEvalTrends(datasetId || undefined);
    setTrends(nextTrends);
  }

  async function saveDataset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const dataset = await createEvalDataset({
        code: datasetCode,
        name: datasetName,
        description: datasetDescription
      });
      setSelectedDatasetId(dataset.id);
      setNotice("Eval dataset saved");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function saveCase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedDatasetId) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await createEvalCase(selectedDatasetId, {
        case_type: caseType,
        input: parseJson(caseInput, "Input"),
        expected: parseJson(caseExpected, "Expected"),
        metadata: parseJson(caseMetadata, "Metadata")
      });
      setNotice("Eval case created");
      await refreshCases(selectedDatasetId);
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function runEval() {
    if (!selectedDatasetId) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const detail = await runEvalDataset({
        eval_dataset_id: selectedDatasetId,
        config: { source: "admin_evals_page" }
      });
      setSelectedRunId(detail.run.id);
      setResults(detail.results);
      setNotice(`Eval run ${detail.run.status}`);
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function createCaseFromFeedback(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedDatasetId || !feedbackId.trim()) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await createEvalCaseFromFeedback(selectedDatasetId, {
        feedback_id: feedbackId,
        metadata: { source: "admin_feedback_import" }
      });
      setFeedbackId("");
      setNotice("Feedback converted to eval case");
      await refreshCases(selectedDatasetId);
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function reviewCase(caseId: string, reviewStatus: "approved" | "rejected") {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await reviewEvalCase(caseId, {
        review_status: reviewStatus,
        review_note: `Reviewed from admin page as ${reviewStatus}`
      });
      setNotice(`Case ${reviewStatus}`);
      await refreshCases(selectedDatasetId);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function exportReport() {
    if (!selectedRunId) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const report = await exportEvalRun(selectedRunId);
      setNotice(`Report exported: ${String(report.summary ? "ready" : "empty")}`);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M5 Eval System" title="Evals">
      <>
        <section className="module-hero panel">
          <div>
            <p className="eyebrow">pivot-eval</p>
            <h2>Eval System</h2>
          </div>
          <button className="primary-action eval-action" disabled={busy || !selectedDatasetId} onClick={runEval} type="button">
            <Play size={16} />
            Run
          </button>
          <button className="primary-action eval-action" disabled={busy || !selectedRunId} onClick={() => void exportReport()} type="button">
            <Download size={16} />
            Export
          </button>
        </section>

        <section className="metric-grid overview-metrics">
          <div className="metric-card neutral">
            <span>Datasets</span>
            <strong>{aggregate.datasets}</strong>
          </div>
          <div className="metric-card good">
            <span>Cases</span>
            <strong>{aggregate.cases}</strong>
          </div>
          <div className="metric-card neutral">
            <span>Runs</span>
            <strong>{aggregate.runs}</strong>
          </div>
          <div className="metric-card good">
            <span>Latest Score</span>
            <strong>{aggregate.score}</strong>
          </div>
          <div className="metric-card neutral">
            <span>Trend Points</span>
            <strong>{trends.length}</strong>
          </div>
        </section>

        {(notice || error) && <div className={`notice wide ${error ? "error" : ""}`}>{error ?? notice}</div>}

        <section className="eval-grid">
          <form className="panel eval-form" onSubmit={saveDataset}>
            <div className="form-heading">
              <Save size={16} />
              <h2>Dataset</h2>
            </div>
            <label className="field">
              Code
              <input onChange={(event) => setDatasetCode(event.target.value)} value={datasetCode} />
            </label>
            <label className="field">
              Name
              <input onChange={(event) => setDatasetName(event.target.value)} value={datasetName} />
            </label>
            <label className="field">
              Description
              <textarea onChange={(event) => setDatasetDescription(event.target.value)} value={datasetDescription} />
            </label>
            <button className="primary-action" disabled={busy} type="submit">
              Save Dataset
            </button>
          </form>

          <form className="panel eval-form" onSubmit={saveCase}>
            <div className="form-heading">
              <FilePlus2 size={16} />
              <h2>Case</h2>
            </div>
            <label className="field">
              Dataset
              <select onChange={(event) => setSelectedDatasetId(event.target.value)} value={selectedDatasetId}>
                {datasets.map((dataset) => (
                  <option key={dataset.id} value={dataset.id}>
                    {dataset.code}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Type
              <select onChange={(event) => setCaseType(event.target.value)} value={caseType}>
                {caseTypes.map((type) => (
                  <option key={type} value={type}>
                    {type}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Input
              <textarea onChange={(event) => setCaseInput(event.target.value)} value={caseInput} />
            </label>
            <label className="field">
              Expected
              <textarea onChange={(event) => setCaseExpected(event.target.value)} value={caseExpected} />
            </label>
            <label className="field">
              Metadata
              <textarea onChange={(event) => setCaseMetadata(event.target.value)} value={caseMetadata} />
            </label>
            <button className="primary-action" disabled={busy || !selectedDatasetId} type="submit">
              Save Case
            </button>
          </form>

          <form className="panel eval-form" onSubmit={createCaseFromFeedback}>
            <div className="form-heading">
              <RefreshCw size={16} />
              <h2>Feedback</h2>
            </div>
            <label className="field">
              Feedback ID
              <input onChange={(event) => setFeedbackId(event.target.value)} value={feedbackId} />
            </label>
            <button className="primary-action" disabled={busy || !selectedDatasetId || !feedbackId.trim()} type="submit">
              Convert
            </button>
            <div className="eval-selected">
              <span>Dataset</span>
              <strong>{selectedDataset?.code ?? "none"}</strong>
            </div>
            <div className="eval-selected">
              <span>Run</span>
              <strong>{selectedRun?.status ?? "none"}</strong>
            </div>
          </form>
        </section>

        <section className="panel table-panel wide">
          <div className="table-header">
            <h2>Datasets</h2>
            <span>{datasets.length}</span>
          </div>
          <div className="data-table eval-dataset-table">
            <div className="data-row header">
              <span>Code</span>
              <span>Status</span>
              <span>Counts</span>
              <span>Updated</span>
            </div>
            {datasets.map((dataset) => (
              <button
                className={`data-row interactive ${dataset.id === selectedDatasetId ? "active" : ""}`}
                key={dataset.id}
                onClick={() => setSelectedDatasetId(dataset.id)}
                type="button"
              >
                <span>
                  <strong>{dataset.code}</strong>
                  <small>{dataset.name}</small>
                </span>
                <span className={`status-chip ${dataset.latest_run_status ?? "draft"}`}>
                  {dataset.latest_run_status ?? "draft"}
                </span>
                <span>
                  {dataset.case_count} cases / {dataset.run_count} runs
                </span>
                <span>{shortDate(dataset.updated_at)}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="panel table-panel wide">
          <div className="table-header">
            <h2>Metric Trend</h2>
            <span>{trends.length}</span>
          </div>
          <div className="data-table eval-trend-table">
            <div className="data-row header">
              <span>Date</span>
              <span>Runs</span>
              <span>Score</span>
              <span>Results</span>
            </div>
            {trends.map((trend) => (
              <div className="data-row" key={trend.bucket_date}>
                <span>{trend.bucket_date}</span>
                <span>{trend.run_count}</span>
                <span>{Math.round(Number(trend.average_score ?? 0) * 100)}%</span>
                <span>
                  {trend.passed_count} passed / {trend.failed_count} failed
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="panel table-panel wide">
          <div className="table-header">
            <h2>Cases</h2>
            <span>{cases.length}</span>
          </div>
          <div className="data-table eval-case-table">
            <div className="data-row header">
              <span>Type</span>
              <span>Input</span>
              <span>Expected</span>
              <span>Review</span>
            </div>
            {cases.map((item) => (
              <div className="data-row" key={item.id}>
                <span className="status-chip active">{item.case_type}</span>
                <span>{compactJson(item.input)}</span>
                <span>{compactJson(item.expected)}</span>
                <span className="eval-review-actions">
                  <strong className={`status-chip ${item.review_status}`}>{item.review_status}</strong>
                  <button disabled={busy} onClick={() => void reviewCase(item.id, "approved")} title="Approve case" type="button">
                    <CheckCircle2 size={15} />
                  </button>
                  <button disabled={busy} onClick={() => void reviewCase(item.id, "rejected")} title="Reject case" type="button">
                    <XCircle size={15} />
                  </button>
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="panel table-panel wide">
          <div className="table-header">
            <h2>Runs</h2>
            <span>{runs.length}</span>
          </div>
          <div className="data-table eval-run-table">
            <div className="data-row header">
              <span>Run</span>
              <span>Status</span>
              <span>Results</span>
              <span>Score</span>
              <span>Created</span>
            </div>
            {runs.map((run) => (
              <button
                className={`data-row interactive ${run.id === selectedRunId ? "active" : ""}`}
                key={run.id}
                onClick={() => setSelectedRunId(run.id)}
                type="button"
              >
                <span>{run.id}</span>
                <span className={`status-chip ${run.status}`}>{run.status}</span>
                <span>
                  {run.passed_count} passed / {run.failed_count} failed
                </span>
                <span>{Math.round(Number(run.summary.average_score ?? 0) * 100)}%</span>
                <span>{shortDate(run.created_at)}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="panel table-panel wide">
          <div className="table-header">
            <h2>Results</h2>
            <span>{results.length}</span>
          </div>
          <div className="data-table eval-result-table">
            <div className="data-row header">
              <span>Case</span>
              <span>Status</span>
              <span>Score</span>
              <span>Reason</span>
            </div>
            {results.map((result) => (
              <div className="data-row" key={result.id}>
                <span>{result.case_type}</span>
                <span className={`status-chip ${result.status}`}>{result.status}</span>
                <span>{Math.round(Number(result.metrics.score ?? 0) * 100)}%</span>
                <span>{result.error_message ?? compactJson(result.metrics)}</span>
              </div>
            ))}
          </div>
        </section>
      </>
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

function compactJson(value: unknown) {
  return JSON.stringify(value).slice(0, 220);
}

function shortDate(value: string | null) {
  if (!value) {
    return "-";
  }
  return value.replace("T", " ").slice(0, 19);
}
