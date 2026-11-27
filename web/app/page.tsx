"use client";

import { FormEvent, useEffect, useRef, useState } from "react";

import { useChatSession } from "@/hooks/useChatSession";
import type { Source } from "@/lib/types";

function roleLabel(role: string) {
  if (role === "assistant") return "助手";
  if (role === "system") return "系统";
  return "你";
}

function MessageContent({
  content,
  sources,
}: {
  content: string;
  sources: Source[];
}) {
  const parts = content.split(/(\[[^\[\]]+\])/g);
  return (
    <>
      {parts.map((part, index) => {
        const match = part.match(/^\[([^\[\]]+)\]$/);
        if (!match) {
          return <span key={index}>{part}</span>;
        }
        const chunkId = match[1];
        const sourceIndex = sources.findIndex(
          (source) => source.chunkId === chunkId,
        );
        if (sourceIndex < 0) {
          return (
            <span className="citation invalid" key={index}>
              [{chunkId}]
            </span>
          );
        }
        return (
          <button
            type="button"
            className="citation"
            key={index}
            onClick={() => {
              document
                .getElementById(`source-${sourceIndex}`)
                ?.scrollIntoView({ behavior: "smooth", block: "center" });
            }}
          >
            [{chunkId}]
          </button>
        );
      })}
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
    busy,
    activeRun,
    backgroundRuns,
    send,
    sendTask,
    uploadFile,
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
            <span>{uploading ? "上传中…" : "选择 PDF 入库"}</span>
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
              {backgroundRuns.map((run) => {
                const progress = snapshot?.run_progress?.[run.id];
                const runSteps = steps.filter(
                  (step) => step.run_id === run.id,
                );
                const latestStep = runSteps[runSteps.length - 1];
                return (
                  <article className={`task-card ${run.status}`} key={run.id}>
                    <div className="task-title">
                      <span>{run.type}</span>
                      <span className={`task-status ${run.status}`}>
                        {run.status}
                      </span>
                    </div>
                    <div className="task-meta">
                      {progress?.current_step || latestStep?.name || "queued"}
                    </div>
                    {run.error ? (
                      <div className="step-error">{run.error}</div>
                    ) : null}
                    {run.status === "queued" || run.status === "running" ? (
                      <button
                        type="button"
                        className="task-cancel"
                        onClick={() => void cancelRunById(run.id)}
                      >
                        取消
                      </button>
                    ) : null}
                  </article>
                );
              })}
            </div>
          )}
        </aside>
      </div>
    </main>
  );
}
