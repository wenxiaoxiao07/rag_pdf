"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  ApiError,
  cancelRun,
  createSession,
  eventsUrl,
  getDiagnostics,
  getSnapshot,
  listSessions,
  steerRun,
  submitQuery,
  submitTask,
  uploadPdf,
} from "@/lib/api";
import type {
  AnswerEventData,
  DiagnosticSummary,
  EventEnvelope,
  RetrievalEventData,
  SessionSummary,
  Snapshot,
  Source,
  Step,
} from "@/lib/types";

const USER_KEY = "rag_pdf_cloud_user_id";
const SESSION_KEY = "rag_pdf_cloud_session_id";

type ConnectionStatus = "connecting" | "open" | "error";

function ensureUserId(): string {
  const existing = window.localStorage.getItem(USER_KEY);
  if (existing) {
    return existing;
  }
  const value =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `web-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  window.localStorage.setItem(USER_KEY, value);
  return value;
}

export function useChatSession() {
  const [userId, setUserId] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [steps, setSteps] = useState<Step[]>([]);
  const [connection, setConnection] = useState<ConnectionStatus>("connecting");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [taskSubmitting, setTaskSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [diagnostics, setDiagnostics] = useState<DiagnosticSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const userIdRef = useRef("");
  const sessionIdRef = useRef<string | null>(null);
  const lastSeqRef = useRef(0);
  const refreshSeqRef = useRef(0);

  const refresh = useCallback(async () => {
    const sid = sessionIdRef.current;
    const uid = userIdRef.current;
    if (!sid || !uid) {
      return;
    }
    const requestId = ++refreshSeqRef.current;
    const next = await getSnapshot(sid, uid);
    if (requestId !== refreshSeqRef.current) {
      return;
    }
    // 事件可能已经推进 cursor；旧 snapshot 不能覆盖更新的内存状态。
    if (next.last_seq < lastSeqRef.current) {
      return;
    }
    lastSeqRef.current = next.last_seq;
    setSnapshot(next);
  }, []);

  const refreshSessions = useCallback(async () => {
    const uid = userIdRef.current;
    if (!uid) {
      return;
    }
    const { items } = await listSessions(uid);
    setSessions(items);
  }, []);

  const refreshDiagnostics = useCallback(async () => {
    const uid = userIdRef.current;
    if (!uid) {
      return;
    }
    const summary = await getDiagnostics(uid);
    setDiagnostics(summary);
  }, []);

  useEffect(() => {
    const id = ensureUserId();
    userIdRef.current = id;
    setUserId(id);
  }, []);

  useEffect(() => {
    if (!userId) {
      return;
    }
    void refreshDiagnostics().catch(() => undefined);
  }, [userId, refreshDiagnostics]);

  useEffect(() => {
    if (!userId) {
      return;
    }
    let cancelled = false;

    async function bootstrap() {
      setLoading(true);
      setError("");
      try {
        let sid = window.localStorage.getItem(SESSION_KEY);
        if (sid) {
          try {
            const existing = await getSnapshot(sid, userId);
            if (cancelled) return;
            sessionIdRef.current = sid;
            lastSeqRef.current = existing.last_seq;
            setSessionId(sid);
            setSnapshot(existing);
            setLoading(false);
            void refreshSessions().catch(() => undefined);
            return;
          } catch (err) {
            if (!(err instanceof ApiError) || err.status !== 404) {
              throw err;
            }
            window.localStorage.removeItem(SESSION_KEY);
            sid = null;
          }
        }

        const created = await createSession(userId);
        if (cancelled) return;
        window.localStorage.setItem(SESSION_KEY, created.id);
        sessionIdRef.current = created.id;
        lastSeqRef.current = 0;
        setSessionId(created.id);
        const fresh = await getSnapshot(created.id, userId);
        if (cancelled) return;
        lastSeqRef.current = fresh.last_seq;
        setSnapshot(fresh);
        void refreshSessions().catch(() => undefined);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "初始化会话失败");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, [userId, refreshSessions]);

  useEffect(() => {
    if (!userId || !sessionId) {
      return;
    }
    setConnection("connecting");
    const source = new EventSource(
      eventsUrl(sessionId, userId, lastSeqRef.current),
    );

    source.onopen = () => {
      setConnection("open");
      // 重连后补一次 snapshot，避免断线期间只收到部分事件。
      void refresh().catch((err) => {
        setError(err instanceof Error ? err.message : "刷新会话失败");
      });
    };

    source.onerror = () => {
      setConnection("error");
    };

    source.onmessage = (event) => {
      let envelope: EventEnvelope;
      try {
        envelope = JSON.parse(event.data) as EventEnvelope;
      } catch {
        return;
      }
      if (envelope.seq <= lastSeqRef.current) {
        return;
      }
      lastSeqRef.current = envelope.seq;
      const lane = String(
        (envelope.data as { lane?: string }).lane ?? "foreground",
      );

      if (envelope.type === "retrieval.completed") {
        const data = envelope.data as unknown as RetrievalEventData;
        if (Array.isArray(data.sources)) {
          setSources(data.sources);
        }
      }

      if (
        envelope.type === "step.started" ||
        envelope.type === "step.completed" ||
        envelope.type === "step.failed"
      ) {
        const data = envelope.data as unknown as Omit<Step, "run_id">;
        const step: Step = {
          ...data,
          run_id: envelope.run_id ?? "",
        };
        setSteps((current) => {
          const index = current.findIndex(
            (item) =>
              item.run_id === step.run_id && item.step_id === step.step_id,
          );
          if (index < 0) {
            return [...current, step];
          }
          const next = [...current];
          next[index] = { ...next[index], ...step };
          return next;
        });
      }

      if (
        envelope.type === "answer.completed" ||
        envelope.type === "run.completed"
      ) {
        const data = envelope.data as unknown as AnswerEventData;
        if (lane !== "background" && Array.isArray(data.sources)) {
          setSources(data.sources);
        }
        void refresh().catch((err) => {
          setError(err instanceof Error ? err.message : "刷新会话失败");
        });
      }

      if (envelope.type === "run.failed") {
        const message = String(envelope.data.error ?? "生成失败");
        setError(message);
        void refresh().catch(() => undefined);
      }

      if (envelope.type === "run.cancelled") {
        void refresh().catch(() => undefined);
      }

      if (
        (envelope.type === "run.queued" || envelope.type === "run.started") &&
        lane !== "background"
      ) {
        setPending(true);
        setSources([]);
        if (envelope.type === "run.queued") {
          setSteps([]);
        }
      }

      if (
        (envelope.type === "answer.completed" ||
          envelope.type === "run.completed" ||
          envelope.type === "run.failed" ||
          envelope.type === "run.cancelled") &&
        lane !== "background"
      ) {
        setPending(false);
      }

      if (envelope.type === "run.completed" && lane === "background") {
        void refreshDiagnostics().catch(() => undefined);
      }
    };

    return () => {
      source.close();
    };
  }, [sessionId, userId, refresh, refreshDiagnostics]);

  const send = useCallback(
    async (question: string) => {
      const sid = sessionIdRef.current;
      const uid = userIdRef.current;
      if (!sid || !uid || pending) {
        return;
      }
      const query = question.trim();
      if (!query) {
        return;
      }
      setPending(true);
      setError("");
      try {
        await submitQuery(sid, uid, query);
        await refresh();
      } catch (err) {
        setError(err instanceof Error ? err.message : "提交失败");
        setPending(false);
      }
    },
    [pending, refresh],
  );

  const sendTask = useCallback(
    async (taskType: string, question: string) => {
      const sid = sessionIdRef.current;
      const uid = userIdRef.current;
      if (!sid || !uid || taskSubmitting) {
        return;
      }
      const query = question.trim();
      if (!query) {
        return;
      }
      setTaskSubmitting(true);
      setError("");
      try {
        await submitTask(sid, uid, taskType, query);
        await refresh();
      } catch (err) {
        setError(err instanceof Error ? err.message : "提交后台任务失败");
      } finally {
        setTaskSubmitting(false);
      }
    },
    [refresh, taskSubmitting],
  );

  const steerTask = useCallback(
    async (runId: string, message: string, mode: "queue" | "interrupt" = "queue") => {
      const sid = sessionIdRef.current;
      const uid = userIdRef.current;
      if (!sid || !uid || !message.trim()) {
        return;
      }
      setError("");
      try {
        await steerRun(sid, uid, runId, message.trim(), mode);
        await refresh();
      } catch (err) {
        setError(err instanceof Error ? err.message : "追加指令失败");
      }
    },
    [refresh],
  );

  const uploadFile = useCallback(
    async (file: File) => {
      const sid = sessionIdRef.current;
      const uid = userIdRef.current;
      if (!sid || !uid || uploading) {
        return;
      }
      setUploading(true);
      setUploadProgress(0);
      setError("");
      try {
        await uploadPdf(sid, uid, file, setUploadProgress);
        setUploadProgress(100);
        await refresh();
        void refreshDiagnostics().catch(() => undefined);
      } catch (err) {
        setError(err instanceof Error ? err.message : "上传失败");
      } finally {
        setUploading(false);
        window.setTimeout(() => setUploadProgress(null), 1200);
      }
    },
    [refresh, refreshDiagnostics, uploading],
  );

  const cancelRunById = useCallback(
    async (runId: string) => {
      const sid = sessionIdRef.current;
      const uid = userIdRef.current;
      if (!sid || !uid) {
        return;
      }
      setError("");
      try {
        await cancelRun(sid, uid, runId);
        await refresh();
      } catch (err) {
        setError(err instanceof Error ? err.message : "取消失败");
      }
    },
    [refresh],
  );

  const cancel = useCallback(async () => {
    const sid = sessionIdRef.current;
    const uid = userIdRef.current;
    if (!sid || !uid) {
      return;
    }
    const activeRun =
      snapshot?.active_foreground_run ??
      snapshot?.active_run ??
      snapshot?.runs.find(
        (run) => run.lane === "foreground" && run.status === "running",
      ) ??
      snapshot?.runs.find(
        (run) => run.lane === "foreground" && run.status === "queued",
      );
    if (!activeRun) {
      return;
    }
    setError("");
    try {
      await cancelRun(sid, uid, activeRun.id);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "取消失败");
    }
  }, [refresh, snapshot]);

  const selectSession = useCallback(
    async (nextSessionId: string) => {
      const uid = userIdRef.current;
      if (!uid || !nextSessionId || nextSessionId === sessionIdRef.current) {
        return;
      }
      setLoading(true);
      setError("");
      try {
        const next = await getSnapshot(nextSessionId, uid);
        window.localStorage.setItem(SESSION_KEY, nextSessionId);
        sessionIdRef.current = nextSessionId;
        lastSeqRef.current = next.last_seq;
        setSessionId(nextSessionId);
        setSnapshot(next);
        setSources([]);
        setSteps([]);
        void refreshSessions().catch(() => undefined);
      } catch (err) {
        setError(err instanceof Error ? err.message : "切换会话失败");
      } finally {
        setLoading(false);
      }
    },
    [refreshSessions],
  );

  const newSession = useCallback(async () => {
    const uid = userIdRef.current;
    if (!uid) {
      return;
    }
    setLoading(true);
    setError("");
    try {
      const created = await createSession(uid);
      window.localStorage.setItem(SESSION_KEY, created.id);
      sessionIdRef.current = created.id;
      lastSeqRef.current = 0;
      setSessionId(created.id);
      setSources([]);
      setSteps([]);
      const fresh = await getSnapshot(created.id, uid);
      lastSeqRef.current = fresh.last_seq;
      setSnapshot(fresh);
      void refreshSessions().catch(() => undefined);
    } catch (err) {
      setError(err instanceof Error ? err.message : "新建会话失败");
    } finally {
      setLoading(false);
    }
  }, [refreshSessions]);

  const activeRun =
    snapshot?.active_foreground_run ??
    snapshot?.active_run ??
    snapshot?.runs.find(
      (run) => run.lane === "foreground" && run.status === "running",
    ) ??
    snapshot?.runs.find(
      (run) => run.lane === "foreground" && run.status === "queued",
    ) ??
    null;
  const backgroundRuns =
    snapshot?.runs.filter((run) => run.lane === "background") ?? [];
  const busy = pending || Boolean(activeRun);

  return {
    userId,
    sessionId,
    sessions,
    snapshot,
    sources,
    steps,
    connection,
    error,
    loading,
    pending,
    taskSubmitting,
    uploading,
    uploadProgress,
    diagnostics,
    busy,
    activeRun,
    backgroundRuns,
    send,
    sendTask,
    uploadFile,
    steerTask,
    cancel,
    cancelRunById,
    newSession,
    selectSession,
  };
}
