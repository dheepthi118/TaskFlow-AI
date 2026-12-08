import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props { children: ReactNode; }
interface State { error: Error | null; }

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("TaskFlow AI render error:", error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div style={{
          minHeight: "100vh", display: "flex", alignItems: "center",
          justifyContent: "center", flexDirection: "column", gap: 16,
          fontFamily: "system-ui, sans-serif", padding: 32,
          background: "#171514", color: "#F5EBDD",
        }}>
          <div style={{ fontSize: 48 }}>⚠️</div>
          <h1 style={{ fontSize: 24, fontWeight: 700, margin: 0 }}>
            Something went wrong
          </h1>
          <pre style={{
            background: "#4B3028", color: "#F5EBDD", padding: 16,
            borderRadius: 8, maxWidth: 640, overflowX: "auto",
            fontSize: 13, whiteSpace: "pre-wrap", wordBreak: "break-all",
          }}>
            {this.state.error.message}
            {"\n\n"}
            {this.state.error.stack?.split("\n").slice(0, 6).join("\n")}
          </pre>
          <p style={{ color: "#C4A996", fontSize: 14 }}>
            Copy the error above and paste it in the chat for an instant fix.
          </p>
          <button
            onClick={() => window.location.reload()}
            style={{
              background: "#E87932", color: "#171514", border: "none",
              borderRadius: 8, padding: "10px 24px", cursor: "pointer",
              fontSize: 14, fontWeight: 600,
            }}
          >
            Reload page
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
