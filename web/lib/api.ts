import type {
  CommandResponse,
  DiagnosticSummary,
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

export function uploadPdf(
  sessionId: string,
  userId: string,
  file: File,
  onProgress?: (percent: number) => void,
): Promise<UploadResponse> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("session_id", sessionId);
    form.append("file", file);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE_URL}/api/v1/uploads`);
    xhr.setRequestHeader("X-User-Id", userId);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };
    xhr.onerror = () => reject(new ApiError(0, "网络错误，上传失败"));
    xhr.onload = () => {
      let payload: unknown = null;
      try {
        payload = JSON.parse(xhr.responseText || "{}");
      } catch {
        payload = null;
      }
      if (xhr.status < 200 || xhr.status >= 300) {
        const detail = (payload as { detail?: string | { message?: string } })
          ?.detail;
        const message =
          typeof detail === "string"
            ? detail
            : detail?.message || `上传失败（${xhr.status}）`;
        reject(new ApiError(xhr.status, message));
        return;
      }
      resolve(payload as UploadResponse);
    };
    xhr.send(form);
  });
}

export function getDiagnostics(userId: string): Promise<DiagnosticSummary> {
  return request<DiagnosticSummary>("/api/v1/diagnostics", { method: "GET" }, userId);
}

export function steerRun(
  sessionId: string,
  userId: string,
  runId: string,
  message: string,
  mode: "queue" | "interrupt" = "queue",
): Promise<CommandResponse> {
  return request<CommandResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/commands`,
    {
      method: "POST",
      body: JSON.stringify({
        command_id: crypto.randomUUID(),
        type: "steer_run",
        payload: { run_id: runId, message, mode },
      }),
    },
    userId,
  );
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
