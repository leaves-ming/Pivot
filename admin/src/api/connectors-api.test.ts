import { afterEach, describe, test, vi } from "vitest";
import {
  bindFeishuCredential,
  bindGitHubCredential,
  getFeishuConnector,
  getFeishuCredential,
  getGitHubConnector,
  getGitHubCredential,
  listFeishuGroups,
  listGitHubRepos,
  readGitHubFile,
  readGitHubIssue,
  readGitHubPullRequest,
  searchGitHubRepos,
  sendFeishuMessage,
  upsertFeishuGroup
} from "./connectors";
import { expectCall, stubApiResponse } from "./test-support";

describe("connectors api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("uses GitHub and Feishu connector routes", async () => {
    const fetchMock = stubApiResponse({});

    await getGitHubConnector();
    await getGitHubCredential();
    await bindGitHubCredential({ token: "ghp_demo", scopes: ["repo:read"], auth_type: "user_token" });
    await listGitHubRepos();
    await searchGitHubRepos({ query: "pivot" });
    await readGitHubFile({ repo: "pivot/repo", path: "README.md", reference: "main" });
    await readGitHubIssue({ repo: "pivot/repo", number: 1 });
    await readGitHubPullRequest({ repo: "pivot/repo", number: 2 });
    await getFeishuConnector();
    await getFeishuCredential();
    await bindFeishuCredential({ app_id: "cli_demo", app_secret: "secret", auth_type: "app" });
    await listFeishuGroups();
    await upsertFeishuGroup({
      name: "Training",
      chat_id: "oc_demo",
      message_template: "Hello",
      enabled: true,
      metadata: {}
    });
    await sendFeishuMessage({
      chat_id: "oc_demo",
      title: "Training",
      message: "Required",
      metadata: {}
    });

    expectCall(fetchMock, 1, "/api/admin/connectors/github");
    expectCall(fetchMock, 2, "/api/admin/connectors/github/credential");
    expectCall(fetchMock, 3, "/api/admin/connectors/github/credential", { method: "POST" });
    expectCall(fetchMock, 4, "/api/admin/connectors/github/repos");
    expectCall(fetchMock, 5, "/api/admin/connectors/github/repos/search", { method: "POST" });
    expectCall(fetchMock, 6, "/api/admin/connectors/github/read-file", { method: "POST" });
    expectCall(fetchMock, 7, "/api/admin/connectors/github/issues/read", { method: "POST" });
    expectCall(fetchMock, 8, "/api/admin/connectors/github/pulls/read", { method: "POST" });
    expectCall(fetchMock, 9, "/api/admin/connectors/feishu");
    expectCall(fetchMock, 10, "/api/admin/connectors/feishu/credential");
    expectCall(fetchMock, 11, "/api/admin/connectors/feishu/credential", { method: "POST" });
    expectCall(fetchMock, 12, "/api/admin/connectors/feishu/groups");
    expectCall(fetchMock, 13, "/api/admin/connectors/feishu/groups", { method: "POST" });
    expectCall(fetchMock, 14, "/api/admin/connectors/feishu/send-message", {
      method: "POST"
    });
  });
});
