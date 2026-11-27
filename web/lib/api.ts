import type {
  CommandResponse,
  Run,
  Session,
  SessionSummary,
  Snapshot,
  UploadResponse,
} from "./types";

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(
  path: string,
  init: RequestInit,
  userId: string,
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": userId,
      ...(init.headers ?? {}),
    },
  });
  if (!response.ok) {
    let message = `请求失败（${response.status}）`;
    try {
      const payload = (await response.json()) as {
        detail?: string | { message?: string };
      };
      if (typeof payload.detail === "string") {
        message = payload.detail;
      } else if (payload.detail?.message) {
        message = payload.detail.message;
      }
    } catch {
      // 保持默认错误信息。
    }
    throw new ApiError(response.status, message);
  }
  return (await response.json()) as T;
}

export function createSession(userId: string): Promise<Session> {
  return request<Session>(
    "/api/v1/sessions",
    { method: "POST", body: JSON.stringify({}) },
    userId,
  );
}

export function listSessions(
  userId: string,
): Promise<{ items: SessionSummary[] }> {
  return request<{ items: SessionSummary[] }>(
    "/api/v1/sessions",
    { method: "GET" },
    userId,
  );
}

export function getSnapshot(
  sessionId: string,
  userId: string,
): Promise<Snapshot> {
  return request<Snapshot>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/snapshot`,
    { method: "GET" },
    userId,
  );
}

export function submitQuery(
  sessionId: string,
  userId: string,
  query: string,
  topK = 6,
): Promise<CommandResponse> {
  return request<CommandResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/commands`,
    {
      method: "POST",
      body: JSON.stringify({
        command_id: crypto.randomUUID(),
        type: "submit_query",
        payload: { query, top_k: topK },
      }),
    },
    userId,
  );
}

export async function uploadPdf(
  sessionId: string,
  userId: string,
  file: File,
): Promise<UploadResponse> {
  const form = new FormData();
  form.append("session_id", sessionId);
  form.append("file", file);
  const response = await fetch(`${API_BASE_URL}/api/v1/uploads`, {
    method: "POST",
    headers: { "X-User-Id": userId },
    body: form,
  });
  if (!response.ok) {
    let message = `上传失败（${response.status}）`;
    try {
      const payload = (await response.json()) as {
        detail?: string | { message?: string };
      };
      if (typeof payload.detail === "string") {
        message = payload.detail;
      } else if (payload.detail?.message) {
        message = payload.detail.message;
      }
    } catch {
      // 保持默认错误信息。
    }
    throw new ApiError(response.status, message);
  }
  return (await response.json()) as UploadResponse;
}

export function submitTask(
  sessionId: string,
  userId: string,
  taskType: string,
  query: string,
  paperIds: string[] = [],
): Promise<CommandResponse> {
  return request<CommandResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/commands`,
    {
      method: "POST",
      body: JSON.stringify({
        command_id: crypto.randomUUID(),
        type: "submit_task",
        payload: {
          task_type: taskType,
          query,
          paper_ids: paperIds,
        },
      }),
    },
    userId,
  );
}

export function cancelRun(
  sessionId: string,
  userId: string,
  runId: string,
): Promise<CommandResponse> {
  return request<CommandResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/commands`,
    {
      method: "POST",
      body: JSON.stringify({
        command_id: crypto.randomUUID(),
        type: "cancel_run",
        payload: { run_id: runId },
      }),
    },
    userId,
  );
}

export function getRun(runId: string, userId: string): Promise<Run> {
  return request<Run>(
    `/api/v1/runs/${encodeURIComponent(runId)}`,
    { method: "GET" },
    userId,
  );
}

export function eventsUrl(
  sessionId: string,
  userId: string,
  after: number,
): string {
  return `${API_BASE_URL}/api/v1/sessions/${encodeURIComponent(
    sessionId,
  )}/events?after=${after}&user_id=${encodeURIComponent(userId)}`;
}
