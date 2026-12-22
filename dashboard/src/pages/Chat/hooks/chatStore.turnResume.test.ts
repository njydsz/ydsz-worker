import { afterEach, describe, expect, it, vi } from "vitest";
import {
  getSnapshot,
  hydrateTurn,
  removeSession,
  resumeTurn,
} from "./chatStore";

vi.mock("../../../api/config", () => ({
  getApiUrl: (path: string) => `/api${path}`,
}));

const SESSION = "test-turn-resume";

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  readyState = 0;
  sent: string[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;

  constructor() {
    FakeWebSocket.instances.push(this);
    queueMicrotask(() => {
      this.readyState = 1;
      this.onopen?.();
    });
  }

  send(data: string) {
    this.sent.push(data);
  }

  close() {
    this.readyState = 3;
    this.onclose?.();
  }
}

describe("checkpoint resume", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    removeSession(SESSION);
  });

  it("hydrates a resumable outcome and marks a lone running turn unconfirmed", () => {
    hydrateTurn(
      SESSION,
      { id: "t1", status: "failed", phase: "ended", can_resume: true },
      false,
    );
    expect(getSnapshot(SESSION).lastTurn?.can_resume).toBe(true);

    hydrateTurn(
      SESSION,
      { id: "t2", status: "running", phase: "streaming_text" },
      false,
    );
    const lone = getSnapshot(SESSION).lastTurn;
    expect(lone?.phase).toBe("unconfirmed");
    expect(lone?.can_resume).toBe(false);
  });

  it("sends resume_turn with the persisted turn id", async () => {
    hydrateTurn(
      SESSION,
      { id: "t1", status: "failed", phase: "ended", can_resume: true },
      false,
    );

    const realWs = globalThis.WebSocket;
    FakeWebSocket.instances = [];
    globalThis.WebSocket = FakeWebSocket as unknown as typeof WebSocket;
    try {
      const pending = resumeTurn(SESSION, "agent-1", "", SESSION);
      await Promise.resolve();
      await Promise.resolve();

      const ws = FakeWebSocket.instances[0];
      expect(ws).toBeDefined();
      const first = ws.sent[0] ? JSON.parse(ws.sent[0]) : null;
      expect(first).toMatchObject({
        type: "resume_turn",
        thread_id: SESSION,
        expected_turn_id: "t1",
      });

      ws.onmessage?.({
        data: JSON.stringify({
          type: "turn.ended",
          turn_id: "t1",
          thread_id: SESSION,
          last_turn: { id: "t1", status: "done", phase: "ended" },
        }),
      });
      await pending;

      expect(getSnapshot(SESSION).lastTurn?.status).toBe("done");
      expect(getSnapshot(SESSION).isStreaming).toBe(false);
    } finally {
      globalThis.WebSocket = realWs;
    }
  });

  it("does nothing without a resumable turn", async () => {
    hydrateTurn(SESSION, { id: "t3", status: "done", phase: "ended" }, false);
    const realWs = globalThis.WebSocket;
    FakeWebSocket.instances = [];
    globalThis.WebSocket = FakeWebSocket as unknown as typeof WebSocket;
    try {
      await resumeTurn(SESSION, "agent-1", "", SESSION);
      expect(FakeWebSocket.instances).toHaveLength(0);
    } finally {
      globalThis.WebSocket = realWs;
    }
  });
});
