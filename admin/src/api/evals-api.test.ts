import { afterEach, describe, test, vi } from "vitest";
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
  runEval
} from "./evals";
import { expectCall, stubApiResponse } from "./test-support";

describe("evals api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("uses dataset, case, run, trend, and export routes", async () => {
    const fetchMock = stubApiResponse([]);

    await listEvalDatasets();
    await createEvalDataset({
      code: "regression",
      name: "Regression",
      description: "Core regression"
    });
    await listEvalCases("dataset-1");
    await createEvalCase("dataset-1", {
      case_type: "rag",
      input: { question: "question" },
      expected: { answer: "answer" },
      metadata: {}
    });
    await createEvalCaseFromFeedback("dataset-1", { feedback_id: "feedback-1", metadata: {} });
    await reviewEvalCase("case-1", { review_status: "approved", review_note: "ok" });
    await listEvalRuns();
    await runEval({ eval_dataset_id: "dataset-1", config: { mode: "smoke" } });
    await getEvalRun("run-1");
    await listEvalTrends("dataset-1");
    await exportEvalRun("run-1");

    expectCall(fetchMock, 1, "/api/admin/evals/datasets");
    expectCall(fetchMock, 2, "/api/admin/evals/datasets", { method: "POST" });
    expectCall(fetchMock, 3, "/api/admin/evals/datasets/dataset-1/cases");
    expectCall(fetchMock, 4, "/api/admin/evals/datasets/dataset-1/cases", { method: "POST" });
    expectCall(fetchMock, 5, "/api/admin/evals/datasets/dataset-1/cases/from-feedback", {
      method: "POST"
    });
    expectCall(fetchMock, 6, "/api/admin/evals/cases/case-1/review", { method: "POST" });
    expectCall(fetchMock, 7, "/api/admin/evals/runs");
    expectCall(fetchMock, 8, "/api/admin/evals/runs", { method: "POST" });
    expectCall(fetchMock, 9, "/api/admin/evals/runs/run-1");
    expectCall(fetchMock, 10, "/api/admin/evals/trends?dataset_id=dataset-1");
    expectCall(fetchMock, 11, "/api/admin/evals/runs/run-1/export?format=json");
  });
});
