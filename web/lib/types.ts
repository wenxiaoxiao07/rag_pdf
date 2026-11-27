export type SessionStatus = "idle" | "active";

export type RunStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export type RunKind = "chat" | "task";
export type RunLane = "foreground" | "background";

export interface Session {
  id: string;
  user_id: string;
  status: SessionStatus;
  active_run_id: string | null;
  last_seq: number;
  created_at: string;
  updated_at: string;
}

export interface SessionSummary extends Session {
  title: string;
  last_message: string;
  last_message_at: string | null;
}

export interface Message {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  run_id: string | null;
  kind: "chat" | "task_result";
  metadata?: Record<string, unknown>;
  created_at: string;
}

export interface Source {
  chunkId: string;
  parent_chunk_id?: string | null;
  paperId?: string | null;
  title?: string | null;
  year?: number | null;
  section?: string | null;
  section_path?: string | null;
  page_start?: number | null;
  page_end?: number | null;
  score?: number | null;
  is_neighbor?: boolean;
}

export interface Run {
  id: string;
  session_id: string;
  command_id: string;
  type: string;
  status: RunStatus;
  kind: RunKind;
  lane: RunLane;
  input: Record<string, unknown>;
  result: AnswerResult | null;
  error: string | null;
  error_code: string | null;
  cancel_requested: boolean;
  attempt: number;
  available_at: string | null;
  lease_owner: string | null;
  lease_expires_at: string | null;
  heartbeat_at: string | null;
  config: Record<string, unknown> | null;
  prompt_id: string;
  prompt_version: string;
  index_snapshot_id: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface AnswerResult {
  answer: string;
  citations: string[];
  invalid_citations: string[];
  sources: Source[];
  provider: string;
  model: string;
  prompt_id?: string;
  prompt_version?: string;
  prompt_hash?: string;
  retrieval_query?: string;
  retrieved: number;
  context_chars: number;
}

export interface SessionContext {
  session_id: string;
  summary: string;
  summary_upto_message_id: string | null;
  active_paper_id: string;
  entities: string[];
  last_citations: string[];
  turn_count: number;
  updated_at: string;
}

export interface RunProgress {
  run_id: string;
  session_id: string;
  current_step: string | null;
  status: string | null;
  progress: number | null;
  partial_answer: string | null;
  heartbeat_at: string | null;
  updated_at: string;
}

export interface Snapshot {
  session: Session;
  messages: Message[];
  runs: Run[];
  active_run: Run | null;
  active_foreground_run: Run | null;
  active_background_runs: Run[];
  run_progress: Record<string, RunProgress>;
  context: SessionContext | null;
  last_seq: number;
  has_more_messages: boolean;
  next_before: string | null;
}

export interface Step {
  run_id: string;
  step_id: string;
  name: string;
  kind: string;
  status: "running" | "completed" | "failed";
  duration_ms?: number;
  error_type?: string;
  error?: string;
}

export interface EventEnvelope {
  event_id: string;
  event_version: number;
  session_id: string;
  seq: number;
  run_id: string | null;
  type: string;
  durable: boolean;
  data: Record<string, unknown>;
  created_at: string;
}

export interface Diagnostic {
  id: string;
  severity: "ok" | "info" | "warn" | "error" | "fatal";
  component: string;
  title: string;
  message: string;
  remediation: string;
  evidence: Record<string, unknown>;
}

export interface DiagnosticSummary {
  ready: boolean;
  counts: Record<string, number>;
  items: Diagnostic[];
}

export interface UploadResponse {
  upload_id: string;
  run_id?: string;
  status: string;
  sha256?: string;
  bytes?: number;
  paper_id?: string | null;
}

export interface CommandResponse {
  command_id: string;
  run_id: string;
  status: RunStatus | "cancelling";
  kind?: RunKind;
  lane?: RunLane;
}

export interface RetrievalEventData {
  retrieved: number;
  neighbors: number;
  parents?: number;
  context_chars: number;
  sources: Source[];
}

export interface AnswerEventData extends AnswerResult {
  run_id: string;
  status?: RunStatus;
  kind?: RunKind;
  lane?: RunLane;
  message_id?: string;
}

export interface MessageEventData {
  message: Message;
}
