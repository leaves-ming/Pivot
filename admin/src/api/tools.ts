import { apiRequest } from "./client";
import type {
  EnableToolRequest,
  ExecuteToolRequest,
  ExecuteToolResponse,
  SaveToolRequest,
  ToolCall,
  ToolSummary
} from "../types/tool";

export function listTools() {
  return apiRequest<ToolSummary[]>("/api/admin/tools");
}

export function listToolCalls() {
  return apiRequest<ToolCall[]>("/api/admin/tools/calls");
}

export function createTool(request: SaveToolRequest) {
  return apiRequest<ToolSummary>("/api/admin/tools", {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function updateTool(toolId: string, request: SaveToolRequest) {
  return apiRequest<ToolSummary>(`/api/admin/tools/${toolId}`, {
    method: "PATCH",
    body: JSON.stringify(request)
  });
}

export function setToolEnabled(toolId: string, request: EnableToolRequest) {
  return apiRequest<ToolSummary>(`/api/admin/tools/${toolId}/enable`, {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function executeRegisteredTool(toolId: string, request: ExecuteToolRequest) {
  return apiRequest<ExecuteToolResponse>(`/api/admin/tools/${toolId}/execute`, {
    method: "POST",
    body: JSON.stringify(request)
  });
}
