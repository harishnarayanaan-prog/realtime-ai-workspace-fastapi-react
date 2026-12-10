import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { computeBackoffDelay, useDocumentSocket } from "../useDocumentSocket";

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  url: string;
  readyState = 0;
  sent: string[] = [];
  onopen: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  onclose: ((ev: CloseEvent) => void) | null = null;
  closed = false;

  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }

  send(data: string) {
    this.sent.push(data);
  }

  close() {
    this.closed = true;
    this.readyState = 3;
  }

  simulateOpen() {
    this.readyState = 1;
    this.onopen?.(new Event("open"));
  }

  simulateMessage(payload: unknown) {
    this.onmessage?.(new MessageEvent("message", { data: JSON.stringify(payload) }));
  }

  simulateUnexpectedClose() {
    this.readyState = 3;
    this.onclose?.(new CloseEvent("close"));
  }
}

describe("useDocumentSocket", () => {
  beforeEach(() => {
    FakeWebSocket.instances = [];
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("authenticates via first message (never URL) and transitions connection states", () => {
    const { result } = renderHook(() =>
      useDocumentSocket({
        documentId: 7,
        token: "jwt-token-abc",
        wsFactory: (url) => new FakeWebSocket(url) as unknown as WebSocket,
      })
    );

    expect(result.current.status).toBe("connecting");
    const ws = FakeWebSocket.instances[0];
    expect(ws.url).not.toContain("jwt-token-abc");
    expect(ws.url).toContain("/ws/documents/7");

    act(() => {
      ws.simulateOpen();
    });
    expect(JSON.parse(ws.sent[0])).toEqual({ type: "auth", token: "jwt-token-abc" });

    act(() => {
      ws.simulateMessage({
        type: "welcome",
        document: { id: 7, title: "Spec", content: "Hi", version: 1, role: "editor" },
        presence: [{ user_id: 1, username: "alice", role: "editor" }],
      });
    });

    expect(result.current.status).toBe("connected");
    expect(result.current.content).toBe("Hi");
    expect(result.current.version).toBe(1);
    expect(result.current.presence).toHaveLength(1);
  });

  it("reconnects with exponential backoff and cleans up timers on unmount", () => {
    expect(computeBackoffDelay(0, 1000, 5000)).toBe(1000);
    expect(computeBackoffDelay(1, 1000, 5000)).toBe(2000);
    expect(computeBackoffDelay(2, 1000, 5000)).toBe(4000);
    expect(computeBackoffDelay(3, 1000, 5000)).toBe(5000);

    const { result, unmount } = renderHook(() =>
      useDocumentSocket({
        documentId: 9,
        token: "tok",
        baseBackoffMs: 1000,
        maxBackoffMs: 4000,
        wsFactory: (url) => new FakeWebSocket(url) as unknown as WebSocket,
      })
    );

    expect(FakeWebSocket.instances).toHaveLength(1);

    act(() => {
      FakeWebSocket.instances[0].simulateUnexpectedClose();
    });
    expect(result.current.status).toBe("disconnected");
    expect(result.current.reconnectAttempt).toBe(1);

    act(() => {
      vi.advanceTimersByTime(999);
    });
    expect(FakeWebSocket.instances).toHaveLength(1);

    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(FakeWebSocket.instances).toHaveLength(2);

    // Second close waits 2000ms
    act(() => {
      FakeWebSocket.instances[1].simulateUnexpectedClose();
    });
    expect(result.current.reconnectAttempt).toBe(2);

    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(FakeWebSocket.instances).toHaveLength(3);

    // Unmount closes socket and cancels any pending reconnect timer
    act(() => {
      FakeWebSocket.instances[2].simulateUnexpectedClose();
    });
    unmount();
    act(() => {
      vi.advanceTimersByTime(10000);
    });
    expect(FakeWebSocket.instances).toHaveLength(3);
  });
});
