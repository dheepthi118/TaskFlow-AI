import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "./index.css";

// Load app with full error reporting
async function loadApp() {
  try {
    const { default: App } = await import("./App");
    const { AuthProvider } = await import("./context/AuthContext");
    const { ThemeProvider } = await import("./context/ThemeContext");
    const { ToastProvider } = await import("./context/ToastContext");

    const rootElement = document.getElementById("root")!;
    ReactDOM.createRoot(rootElement).render(
      <React.StrictMode>
        <BrowserRouter>
          <ThemeProvider>
            <ToastProvider>
              <AuthProvider>
                <App />
              </AuthProvider>
            </ToastProvider>
          </ThemeProvider>
        </BrowserRouter>
      </React.StrictMode>
    );
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message + "\n\n" + err.stack : String(err);
    document.getElementById("root")!.innerHTML = `
      <div style="font-family:ui-monospace,monospace;padding:40px;background:#171514;color:#F5EBDD;min-height:100vh">
        <h1 style="color:#E87932;font-size:24px;margin-bottom:16px">TaskFlow AI - Startup Error</h1>
        <p style="color:#C4A996;margin-bottom:16px">Copy the error below and paste it in the chat:</p>
        <pre style="background:#4B3028;padding:24px;border-radius:12px;overflow:auto;color:#F5EBDD;font-size:13px;line-height:1.6;white-space:pre-wrap;word-break:break-all">${msg}</pre>
        <button onclick="location.reload()" style="margin-top:24px;background:#E87932;color:#171514;border:none;padding:12px 28px;border-radius:8px;font-size:15px;cursor:pointer;font-weight:600">
          Reload
        </button>
      </div>`;
    console.error("TaskFlow AI startup error:", err);
  }
}

loadApp();
