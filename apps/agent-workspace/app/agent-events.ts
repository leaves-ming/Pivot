import type { AgentRunDetail, AgentRunSummary } from "./api-client";

export type CodeAction = "github_repo_search" | "github_read_file";

export type RepoHit = {
  full_name?: string;
  private?: boolean;
  default_branch?: string;
  description?: string;
};

export type ReadFilePreview = {
  repo: string;
  path: string;
  reference: string;
  content: string;
};

export function codeToolInput(
  action: CodeAction,
  repo: string,
  reference: string,
  path: string,
  query: string,
): Record<string, unknown> {
  if (action === "github_read_file") {
    return {
      repo: repo.trim(),
      path: path.trim(),
      reference: reference.trim() || "main",
    };
  }
  return {
    query: query.trim(),
    repo: repo.trim(),
    reference: reference.trim() || "main",
  };
}

export function codePrompt(action: CodeAction, repo: string, reference: string, path: string, query: string) {
  if (action === "github_read_file") {
    return `Read ${path.trim()} from ${repo.trim()} at ${reference.trim() || "main"} and summarize the relevant implementation context.`;
  }
  return `Search code repositories for: ${query.trim()}. Preferred repository: ${repo.trim()} at ${reference.trim() || "main"}.`;
}

export function latestObservationOutput(detail: AgentRunDetail | null): Record<string, unknown> | null {
  const observation = [...(detail?.trace ?? [])].reverse().find((event) => event.event_type === "agent.observation");
  const output = observation?.payload.output;
  return output && typeof output === "object" && !Array.isArray(output) ? (output as Record<string, unknown>) : null;
}

export function repoSearchHits(output: Record<string, unknown> | null): RepoHit[] {
  const repos = output?.repos;
  if (!Array.isArray(repos)) {
    return [];
  }
  return repos.filter((repo): repo is RepoHit => Boolean(repo) && typeof repo === "object");
}

export function readFilePreview(output: Record<string, unknown> | null): ReadFilePreview | null {
  if (!output) {
    return null;
  }
  const content = output.content;
  if (typeof content !== "string") {
    return null;
  }
  return {
    repo: typeof output.repo === "string" ? output.repo : "repository",
    path: typeof output.path === "string" ? output.path : "file",
    reference: typeof output.reference === "string" ? output.reference : "main",
    content,
  };
}

export function adminTraceHref(run: AgentRunSummary | null): string | null {
  if (!run) {
    return null;
  }
  return `/traces?run_id=${encodeURIComponent(run.run_id)}`;
}
