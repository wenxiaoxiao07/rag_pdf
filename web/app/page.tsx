"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";

import { useChatSession } from "@/hooks/useChatSession";
import type {
  DiagnosticSummary,
  Run,
  RunProgress,
  Source,
  Step,
} from "@/lib/types";

function roleLabel(role: string) {
  if (role === "assistant") return "助手";
  if (role === "system") return "系统";
  return "你";
}

function prepareMarkdown(content: string, sources: Source[]): string {
  return content.replace(/\[([^\[\]]+)\]/g, (match, chunkId: string) => {
    const sourceIndex = sources.findIndex(
      (source) => source.chunkId === chunkId,
    );
    if (sourceIndex < 0) {
      return match;
    }
    return `[${chunkId}](#source-${sourceIndex})`;
  });
}

function MessageContent({
  content,
  sources,
}: {
  content: string;
  sources: Source[];
}) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      rehypePlugins={[rehypeSanitize]}
      components={{
        a: ({ href, children }) => {
          if (href?.startsWith("#source-")) {
            const sourceIndex = Number(href.replace("#source-", ""));
            return (
              <button
                type="button"
                className="citation"
                onClick={() => {
                  document
                    .getElementById(`source-${sourceIndex}`)
                    ?.scrollIntoView({ behavior: "smooth", block: "center" });
                }}
              >
                [{children}]
              </button>
            );
          }
          return (
            <a href={href} target="_blank" rel="noreferrer">
              {children}
            </a>
          );
        },
      }}
    >
      {prepareMarkdown(content, sources)}
    </ReactMarkdown>
  );
}

function TaskCard({
  run,
  progress,
  steps,
  onCancel,
  onSteer,
}: {
  run: Run;
  progress?: RunProgress;
  steps: Step[];
  onCancel: (runId: string) => void;
  onSteer: (
    runId: string,
    message: string,
    mode: "queue" | "interrupt",
  ) => void;
}) {
  const [message, setMessage] = useState("");
  const [mode, setMode] = useState<"queue" | "interrupt">("queue");
  const latestStep = steps[steps.length - 1];
  const active = run.status === "queued" || run.status === "running";

  return (
    <article className={`task-card ${run.status}`}>
      <div className="task-title">
        <span>{run.type}</span>
        <span className={`task-status ${run.status}`}>{run.status}</span>
      </div>
      <div className="task-meta">
        {progress?.current_step || latestStep?.name || "queued"}
      </div>
      {run.error ? <div className="step-error">{run.error}</div> : null}
      {active ? (
        <div className="task-steer">
          <select
            value={mode}
            onChange={(event) =>
              setMode(event.target.value as "queue" | "interrupt")
            }
            aria-label="追加方式"
          >
            <option value="queue">追加要求</option>
            <option value="interrupt">打断</option>
          </select>
          <input
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            placeholder="给后台任务追加要求"
          />
          <button
            type="button"
            disabled={!message.trim()}
            onClick={() => {
              onSteer(run.id, message, mode);
              setMessage("");
            }}
          >
            发送
          </button>
        </div>
      ) : null}
      {active ? (
        <button
          type="button"
          className="task-cancel"
          onClick={() => onCancel(run.id)}
        >
          取消
        </button>
      ) : null}
    </article>
  );
}

function DiagnosticsPanel({ summary }: { summary: DiagnosticSummary | null }) {
  const items = summary?.items ?? [];
  const visible = items.filter((item) =>
    ["error", "fatal", "warn"].includes(item.severity),
  );
  return (
    <>
      <div className="panel-header steps-header">
        <h2>诊断</h2>
        <span
          className={`health-badge ${
            summary?.ready ? "ok" : summary ? "bad" : ""
          }`}
        >
          {summary ? (summary.ready ? "ready" : "degraded") : "未知"}
        </span>
      </div>
      {visible.length === 0 ? (
        <p className="muted">没有发现需要处理的异常。</p>
      ) : (
        <div className="diagnostic-list">
          {visible.slice(0, 4).map((item) => (
            <article
              className={`diagnostic-card ${item.severity}`}
              key={item.id}
            >
              <div className="diagnostic-title">{item.title}</div>
              <div className="diagnostic-message">{item.message}</div>
              {item.remediation ? (
                <div className="diagnostic-remediation">
                  {item.remediation}
                </div>
              ) : null}
            </article>
          ))}
        </div>
      )}
    </>
  );
}

export default function HomePage() {
  const {
    sessionId,
    sessions,
    snapshot,
    sources,
    steps,
    connection,
    error,
    loading,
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
  } = useChatSession();
  const [question, setQuestion] = useState("");
  const [taskType, setTaskType] = useState("compare");
  const [taskQuery, setTaskQuery] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [snapshot?.messages.length, busy]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = question.trim();
    if (!value || busy) {
      return;
    }
    setQuestion("");
    await send(value);
  }

  async function onSubmitTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = taskQuery.trim();
    if (!value || taskSubmitting) {
      return;
    }
    setTaskQuery("");
    await sendTask(taskType, value);
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <h1>RAG PDF Cloud</h1>
          <p className="subtitle">论文知识库检索与问答</p>
        </div>
        <div className="topbar-actions">
          <select
            className="session-select"
            value={sessionId ?? ""}
            onChange={(event) => void selectSession(event.target.value)}
            disabled={loading || busy || sessions.length === 0}
            aria-label="切换会话"
          >
            {sessions.length === 0 ? (
              <option value="">暂无会话</option>
            ) : (
              sessions.map((session) => (
                <option key={session.id} value={session.id}>
                  {session.title || `会话 ${session.id.slice(0, 8)}`}
                </option>
              ))
            )}
          </select>
          <span className={`connection ${connection}`}>
            {connection === "open"
              ? "已连接"
              : connection === "error"
                ? "重连中"
                : "连接中"}
          </span>
          <button className="ghost" onClick={() => void newSession()}>
            新建会话
          </button>
        </div>
      </header>

      <div className="workspace">
        <section className="chat-panel">
          <div className="chat-scroll">
            {loading && !snapshot ? (
              <p className="muted">正在加载会话…</p>
            ) : null}
            {!loading && snapshot && snapshot.messages.length === 0 ? (
              <div className="empty">
                <h2>开始提问</h2>
                <p>
                  例如：多智能体系统有哪些安全防护技术？V10 会检索子块并回填父块上下文。
                </p>
              </div>
            ) : null}

            {snapshot?.messages.map((message) => (
              <article
                key={message.id}
                className={`message ${message.role}`}
              >
                <div className="message-role">{roleLabel(message.role)}</div>
                <div className="message-content">
                  <MessageContent content={message.content} sources={sources} />
                </div>
              </article>
            ))}

            {busy ? (
              <div className="thinking">
                <span className="dot" />
                <span className="dot" />
                <span className="dot" />
                <span>{activeRun ? `运行中 · ${activeRun.status}` : "提交中"}</span>
              </div>
            ) : null}
            <div ref={bottomRef} />
          </div>

          {error ? (
            <div className="error-banner" role="alert">
              {error}
            </div>
          ) : null}

          <form className="composer" onSubmit={onSubmit}>
            <textarea
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  event.currentTarget.form?.requestSubmit();
                }
              }}
              placeholder="输入问题，Enter 发送，Shift+Enter 换行"
              rows={3}
              disabled={loading}
            />
            <div className="composer-actions">
              <span className="session-id">
                {sessionId ? `会话 ${sessionId.slice(0, 8)}` : "未建立会话"}
              </span>
              <div className="buttons">
                {busy ? (
                  <button type="button" className="danger" onClick={() => void cancel()}>
                    取消
                  </button>
                ) : null}
                <button type="submit" disabled={busy || !question.trim()}>
                  发送
                </button>
              </div>
            </div>
          </form>
        </section>

        <aside className="sources-panel">
          <div className="panel-header">
            <h2>来源</h2>
            <span className="muted">{sources.length} 个片段</span>
          </div>
          {sources.length === 0 ? (
            <p className="muted">检索完成后会在这里显示 sources。</p>
          ) : (
            <div className="source-list">
              {sources.map((source, index) => (
                <article
                  className="source-card"
                  id={`source-${index}`}
                  key={`${source.chunkId}-${index}`}
                >
                  <div className="source-title">
                    <span className="rank">{index + 1}</span>
                    <span>{source.title || source.chunkId}</span>
                  </div>
                  <div className="source-meta">
                    {source.section_path || source.section || "-"}
                  </div>
                  <div className="source-meta">
                    p{source.page_start ?? "-"}–{source.page_end ?? "-"}
                    {typeof source.score === "number"
                      ? ` · score ${source.score.toFixed(3)}`
                      : ""}
                  </div>
                  <code>{source.chunkId}</code>
                  {source.parent_chunk_id ? (
                    <div className="source-parent">
                      parent: {source.parent_chunk_id}
                    </div>
                  ) : null}
                </article>
              ))}
            </div>
          )}

          <div className="panel-header steps-header">
            <h2>步骤</h2>
            <span className="muted">{steps.length} 个阶段</span>
          </div>
          {steps.length === 0 ? (
            <p className="muted">运行时步骤会在这里实时出现。</p>
          ) : (
            <div className="step-list">
              {steps.map((step) => (
                <article
                  className={`step-card ${step.status}`}
                  key={`${step.run_id}-${step.step_id}`}
                >
                  <div className="step-title">
                    <span className={`step-dot ${step.status}`} />
                    <span>{step.name}</span>
                    {typeof step.duration_ms === "number" ? (
                      <span className="step-duration">
                        {Math.round(step.duration_ms)} ms
                      </span>
                    ) : null}
                  </div>
                  <div className="step-meta">
                    {step.kind} · {step.status}
                  </div>
                  {step.error ? (
                    <div className="step-error">{step.error}</div>
                  ) : null}
                </article>
              ))}
            </div>
          )}

          <div className="panel-header steps-header">
            <h2>上传论文</h2>
            <span className="muted">PDF</span>
          </div>
          <label className={`upload-row ${uploading ? "disabled" : ""}`}>
            <input
              type="file"
              accept=".pdf,application/pdf"
              disabled={uploading}
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file) {
                  void uploadFile(file);
                }
              }}
            />
            <span>
              {uploading
                ? `上传中${uploadProgress === null ? "" : ` ${uploadProgress}%`}…`
                : "选择 PDF 入库"}
            </span>
          </label>

          <div className="panel-header steps-header">
            <h2>后台任务</h2>
            <span className="muted">{backgroundRuns.length} 个</span>
          </div>
          <form className="task-composer" onSubmit={onSubmitTask}>
            <select
              value={taskType}
              onChange={(event) => setTaskType(event.target.value)}
              aria-label="任务类型"
            >
              <option value="compare">比较</option>
              <option value="summarize">总结</option>
            </select>
            <input
              value={taskQuery}
              onChange={(event) => setTaskQuery(event.target.value)}
              placeholder="后台任务描述"
              aria-label="后台任务描述"
            />
            <button type="submit" disabled={taskSubmitting || !taskQuery.trim()}>
              {taskSubmitting ? "提交中" : "提交"}
            </button>
          </form>
          {backgroundRuns.length === 0 ? (
            <p className="muted">后台任务不会阻塞当前对话。</p>
          ) : (
            <div className="task-list">
              {backgroundRuns.map((run) => (
                <TaskCard
                  key={run.id}
                  run={run}
                  progress={snapshot?.run_progress?.[run.id]}
                  steps={steps.filter((step) => step.run_id === run.id)}
                  onCancel={(runId) => void cancelRunById(runId)}
                  onSteer={(runId, message, mode) =>
                    void steerTask(runId, message, mode)
                  }
                />
              ))}
            </div>
          )}

          <DiagnosticsPanel summary={diagnostics} />
        </aside>
      </div>
    </main>
  );
}
