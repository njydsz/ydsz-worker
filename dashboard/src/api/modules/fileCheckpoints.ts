import { request } from "../request";

/** Per-turn file checkpoint APIs (``.../threads/{thread_id}/files/*``). */

export interface TurnSummaryFile {
  path: string;
  added: number;
  removed: number;
  write_count: number;
  tool_names: string[];
}

export interface TurnSummary {
  files: TurnSummaryFile[];
  additions: number;
  deletions: number;
  reverted: boolean;
}

export interface LatestCheckpoint {
  message_id: string | null;
}

export interface TurnDiff {
  path: string;
  diff: string;
}

export interface RewindFile {
  path: string;
  before?: string | null;
  after?: string | null;
  reason?: string | null;
  write_count?: number | null;
  tool_names?: string[] | null;
}

export interface RewindPreview {
  safe: RewindFile[];
  unsafe: RewindFile[];
  ignored: RewindFile[];
  can_apply: boolean;
}

export interface RewindApply {
  applied: string[];
  blocked: string[];
}

function filesBase(agentId: string, threadId: string, messageId: string): string {
  return `/agents/${encodeURIComponent(
    agentId,
  )}/threads/${encodeURIComponent(threadId)}/messages/${encodeURIComponent(
    messageId,
  )}/files`;
}

export const fileCheckpointsApi = {
  latestMessage: (
    agentId: string,
    threadId: string,
  ): Promise<LatestCheckpoint> =>
    request<LatestCheckpoint>(
      `/agents/${encodeURIComponent(
        agentId,
      )}/threads/${encodeURIComponent(threadId)}/files/latest-message`,
    ),

  turnSummary: (
    agentId: string,
    threadId: string,
    messageId: string,
  ): Promise<TurnSummary> =>
    request<TurnSummary>(`${filesBase(agentId, threadId, messageId)}/summary`),

  turnDiff: (
    agentId: string,
    threadId: string,
    messageId: string,
    path: string,
  ): Promise<TurnDiff> =>
    request<TurnDiff>(
      `${filesBase(
        agentId,
        threadId,
        messageId,
      )}/diff?path=${encodeURIComponent(path)}`,
    ),

  rewindPreview: (
    agentId: string,
    threadId: string,
    messageId: string,
  ): Promise<RewindPreview> =>
    request<RewindPreview>(
      `${filesBase(agentId, threadId, messageId)}/rewind/preview`,
    ),

  rewindApply: (
    agentId: string,
    threadId: string,
    messageId: string,
  ): Promise<RewindApply> =>
    request<RewindApply>(
      `${filesBase(agentId, threadId, messageId)}/rewind/apply`,
      { method: "POST" },
    ),
};
