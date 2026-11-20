export type SessionStatus = "idle" | "active";

export type RunStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export interface Session {
  id: string;
  user_id: string;
  status: SessionStatus;
  active_run_id: string | null;
  last_seq: number;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  run_id: string | null;
  created_at: string;
}

export interface Source {
  chunkId: string;
  parent_chunk_id?: string | null;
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
  input: Record<string, unknown>;
  result: AnswerResult | null;
  error: string | null;
  cancel_requested: boolean;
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
  retrieved: number;
  context_chars: number;
}

export interface Snapshot {
  session: Session;
  messages: Message[];
  active_run: Run | null;
  runs: Run[];
  last_seq: number;
}

export interface EventEnvelope {
  event_id: string;
  session_id: string;
  seq: number;
  run_id: string | null;
  type: string;
  data: Record<string, unknown>;
  created_at: string;
}

export interface CommandResponse {
  command_id: string;
  run_id: string;
  status: RunStatus | "cancelling";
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
}
