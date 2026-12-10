import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AIPanel } from "../components/AIPanel";
import { ChatPanel } from "../components/ChatPanel";
import { DocumentEditor } from "../components/DocumentEditor";

describe("Security, Viewer Mode, and AI Panel", () => {
  it("enforces read-only mode for viewers across editor, chat, and AI apply", () => {
    render(
      <div>
        <DocumentEditor
          title="Read Only Doc"
          content="Protected content"
          version={3}
          role="viewer"
          status="connected"
          reconnectAttempt={0}
          errorMessage={null}
          presence={[{ user_id: 2, username: "viewer1", role: "viewer" }]}
          onLocalChange={vi.fn()}
          onReconnect={vi.fn()}
        />
        <ChatPanel messages={[]} onSend={vi.fn()} readOnly={true} />
        <AIPanel
          suggestion={{
            action: "summarise",
            suggestion: "Summary text",
            provider: "mock, no LLM",
            is_mock: true,
          }}
          onRequest={vi.fn()}
          onApply={vi.fn()}
          onDismiss={vi.fn()}
          readOnly={true}
          connected={true}
        />
      </div>
    );

    expect(screen.getByTestId("readonly-badge")).toHaveTextContent("Read-only (Viewer)");
    expect(screen.getByLabelText("Document editor")).toBeDisabled();
    expect(screen.getByPlaceholderText("Viewers cannot chat")).toBeDisabled();
    expect(screen.getByRole("button", { name: /apply/i })).toBeDisabled();
  });

  it("renders XSS payloads in documents, chat, and AI output as inert text", () => {
    const xssDoc = `<img src=x onerror="window.__xss=1">`;
    const xssChat = `<script>window.__xssChat=1</script><b>hello</b>`;
    const xssAi = `<svg onload="window.__xssAi=1">suggestion</svg>`;

    const { container } = render(
      <div>
        <DocumentEditor
          title="XSS Test"
          content={xssDoc}
          version={1}
          role="editor"
          status="connected"
          reconnectAttempt={0}
          errorMessage={null}
          presence={[]}
          onLocalChange={vi.fn()}
          onReconnect={vi.fn()}
        />
        <ChatPanel
          messages={[
            {
              id: 1,
              document_id: 1,
              user_id: 1,
              username: "mallory",
              content: xssChat,
              created_at: "2026-12-10T00:00:00Z",
            },
          ]}
          onSend={vi.fn()}
          readOnly={false}
        />
        <AIPanel
          suggestion={{
            action: "summarise",
            suggestion: xssAi,
            provider: "mock, no LLM",
            is_mock: true,
          }}
          onRequest={vi.fn()}
          onApply={vi.fn()}
          onDismiss={vi.fn()}
          readOnly={false}
          connected={true}
        />
      </div>
    );

    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(screen.getByTestId("chat-messages")).toHaveTextContent(xssChat);
    expect(screen.getByText(xssAi)).toBeInTheDocument();
  });

  it("displays AI provider label and requires explicit Apply click", () => {
    const onApply = vi.fn();
    const suggestion = {
      action: "suggest-title" as const,
      suggestion: "Quarterly Sync",
      provider: "mock, no LLM",
      is_mock: true,
    };

    render(
      <AIPanel
        suggestion={suggestion}
        onRequest={vi.fn()}
        onApply={onApply}
        onDismiss={vi.fn()}
        readOnly={false}
        connected={true}
      />
    );

    expect(screen.getByTestId("ai-provider-label")).toHaveTextContent("Provider: mock, no LLM");
    expect(onApply).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: /apply/i }));
    expect(onApply).toHaveBeenCalledWith(suggestion);
  });
});
