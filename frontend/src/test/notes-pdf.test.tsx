import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ToastProvider } from "../context/ToastContext";
import NotesPage from "../pages/NotesPage";
import { notesApi } from "../services/api";
import type { NoteItem } from "../types";

vi.mock("../services/api", () => ({
  notesApi: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
    uploadPdf: vi.fn(),
    summarisePdf: vi.fn(),
    askAboutPdf: vi.fn(),
    pdf: vi.fn(),
    summarise: vi.fn(),
    actionItems: vi.fn(),
  },
  tasksApi: { create: vi.fn() },
}));

const uploadedNote: NoteItem = {
  id: 21,
  title: "roadmap.pdf",
  content: "[Page 1]\nProject Aurora launch deadline Friday.",
  summary: null,
  key_points: null,
  created_at: "2025-01-15T10:00:00Z",
  updated_at: "2025-01-15T10:00:00Z",
  is_pdf: true,
  document_filename: "roadmap.pdf",
  document_size_bytes: 384,
  document_summary: null,
};

const summarizedNote: NoteItem = {
  ...uploadedNote,
  summary: "The launch deadline is Friday.",
  key_points: ["Project Aurora launches Friday."],
  document_summary: {
    overview: "A release plan for Project Aurora.",
    summary: "The launch deadline is Friday.",
    important_points: ["Project Aurora launches Friday."],
    key_takeaways: ["The release plan must be sent before launch."],
    action_items: ["Mira must send the release plan."],
    deadlines: ["Launch deadline: Friday."],
  },
};

describe("PDF notes workspace", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(notesApi.list).mockResolvedValue([]);
  });

  it("uploads a PDF, displays its saved summary, and asks a grounded question", async () => {
    vi.mocked(notesApi.uploadPdf).mockResolvedValue(uploadedNote);
    vi.mocked(notesApi.summarisePdf).mockResolvedValue(summarizedNote);
    vi.mocked(notesApi.askAboutPdf).mockResolvedValue({
      answer: "The launch deadline is Friday.",
      not_found: false,
      evidence: [{ page: 1, quote: "launch deadline Friday" }],
    });

    const { container } = render(
      <ToastProvider>
        <NotesPage />
      </ToastProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: /upload a pdf/i }));
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, {
      target: { files: [new File(["not a PDF"], "notes.txt", { type: "text/plain" })] },
    });
    expect(screen.getByRole("alert")).toHaveTextContent("Choose a PDF file.");

    const pdf = new File(["%PDF-test content"], "roadmap.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [pdf] } });
    expect(screen.getByText("roadmap.pdf")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /upload and summarize/i }));
    expect(await screen.findByText("Document overview")).toBeInTheDocument();
    expect(screen.getByText("A release plan for Project Aurora.")).toBeInTheDocument();
    expect(notesApi.uploadPdf).toHaveBeenCalledWith(pdf, expect.any(Function));
    expect(notesApi.summarisePdf).toHaveBeenCalledWith(uploadedNote.id);

    fireEvent.change(screen.getByPlaceholderText("Ask a question about this PDF…"), {
      target: { value: "When is the launch deadline?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Ask AI" }));

    await waitFor(() => {
      expect(screen.getByText("The launch deadline is Friday.")).toBeInTheDocument();
    });
    expect(screen.getByText("Page 1")).toBeInTheDocument();
    expect(notesApi.askAboutPdf).toHaveBeenCalledWith(
      uploadedNote.id,
      "When is the launch deadline?",
    );
  });
});
