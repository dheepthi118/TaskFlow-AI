import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle, CheckSquare, Download, Eye, FileText, Lightbulb, Loader2,
  MessageCircle, Pencil, Plus, RefreshCw, Save, Sparkles, Trash2, Upload, X,
} from "lucide-react";
import { notesApi, tasksApi } from "../services/api";
import type { DocumentAnswer, NoteItem, SummaryResult } from "../types";
import { useToast } from "../context/ToastContext";
import { EmptyState, Spinner } from "../components/ui/Primitives";
import { fmtDate } from "../utils/format";

function formatFileSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB"];
  let size = bytes / 1024;
  let unitIndex = 0;
  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }
  return `${size.toFixed(1)} ${units[unitIndex]}`;
}

export default function NotesPage() {
  const { toast } = useToast();
  const [notes, setNotes] = useState<NoteItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<NoteItem | null>(null);
  const [editing, setEditing] = useState<NoteItem | null>(null);
  const [creating, setCreating] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newContent, setNewContent] = useState("");
  const [summary, setSummary] = useState<SummaryResult | null>(null);
  const [summarising, setSummarising] = useState(false);
  const [rawText, setRawText] = useState("");
  const [showRawInput, setShowRawInput] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadError, setUploadError] = useState("");
  const [uploadStage, setUploadStage] = useState<"uploading" | "extracting" | null>(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [processingPdfId, setProcessingPdfId] = useState<number | null>(null);
  const [question, setQuestion] = useState("");
  const [documentAnswer, setDocumentAnswer] = useState<DocumentAnswer | null>(null);
  const [askingQuestion, setAskingQuestion] = useState(false);
  const [pdfPreview, setPdfPreview] = useState<{ noteId: number; url: string } | null>(null);
  const [pdfLoadingId, setPdfLoadingId] = useState<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(() => {
    notesApi
      .list()
      .then((ns) => {
        setNotes(ns);
        setSelected((current) => current ?? ns[0] ?? null);
      })
      .catch((e) => toast("error", e.message ?? "Failed to load notes"))
      .finally(() => setLoading(false));
  }, [toast]);

  useEffect(load, [load]);
  useEffect(() => () => {
    if (pdfPreview) URL.revokeObjectURL(pdfPreview.url);
  }, [pdfPreview]);

  const createNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim() || !newContent.trim()) return;
    try {
      const note = await notesApi.create({ title: newTitle, content: newContent });
      setCreating(false);
      setNewTitle("");
      setNewContent("");
      setSelected(note);
      load();
      toast("success", "Note saved");
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Save failed");
    }
  };

  const choosePdfFile = (file?: File) => {
    setUploadError("");
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setUploadError("Choose a PDF file.");
      return;
    }
    if (file.size === 0) {
      setUploadError("The selected PDF is empty.");
      return;
    }
    setSelectedFile(file);
  };

  const summarisePdf = async (noteId: number) => {
    setProcessingPdfId(noteId);
    try {
      const updated = await notesApi.summarisePdf(noteId);
      setNotes((current) => [updated, ...current.filter((note) => note.id !== noteId)]);
      setSelected((current) => current?.id === noteId ? updated : current);
      toast("success", "PDF summary saved");
    } catch (err) {
      toast(
        "error",
        err instanceof Error ? err.message : "The PDF was saved, but summarization failed.",
      );
    } finally {
      setProcessingPdfId(null);
    }
  };

  const uploadSelectedPdf = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile || uploadStage) return;
    setUploadError("");
    setUploadProgress(0);
    setUploadStage("uploading");
    let uploaded: NoteItem;
    try {
      uploaded = await notesApi.uploadPdf(selectedFile, (progress) => {
        setUploadProgress(progress);
        if (progress >= 1) setUploadStage("extracting");
      });
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "PDF upload failed.");
      setUploadStage(null);
      return;
    }

    setUploadStage(null);
    setSelectedFile(null);
    setUploadOpen(false);
    setCreating(false);
    setNotes((current) => [uploaded, ...current.filter((note) => note.id !== uploaded.id)]);
    setSelected(uploaded);
    setSummary(null);
    setDocumentAnswer(null);
    setPdfPreview(null);
    await summarisePdf(uploaded.id);
  };

  const saveEdit = async () => {
    if (!editing) return;
    try {
      const updated = await notesApi.update(editing.id, {
        title: editing.title,
        content: editing.content,
      });
      setEditing(null);
      setSelected(updated);
      load();
      toast("success", "Note updated");
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Update failed");
    }
  };

  const remove = async (id: number) => {
    if (!window.confirm("Delete this note?")) return;
    try {
      await notesApi.remove(id);
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Failed to delete note");
      return;
    }
    if (selected?.id === id) setSelected(null);
    setSummary(null);
    load();
  };

  const summarise = async () => {
    const text = showRawInput ? rawText : selected?.content;
    if (!text?.trim()) return;
    setSummarising(true);
    setSummary(null);
    try {
      const result = await notesApi.summarise(
        showRawInput ? { text } : { note_id: selected?.id },
      );
      setSummary(result);
      if (!showRawInput && selected) {
        setSelected({ ...selected, summary: result.summary, key_points: result.key_points });
      }
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Summarisation failed");
    } finally {
      setSummarising(false);
    }
  };

  const convertToTasks = async (items: string[]) => {
    try {
      for (const item of items) {
        await tasksApi.create({
          title: item,
          category: "From notes",
          estimated_minutes: 45,
        });
      }
      toast("success", `${items.length} task(s) created from action items.`);
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Some action items could not be created.");
    }
  };

  const askAboutPdf = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected?.is_pdf || !question.trim() || askingQuestion) return;
    setAskingQuestion(true);
    setDocumentAnswer(null);
    try {
      setDocumentAnswer(await notesApi.askAboutPdf(selected.id, question.trim()));
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Could not answer that question.");
    } finally {
      setAskingQuestion(false);
    }
  };

  const togglePdfPreview = async (noteId: number) => {
    if (pdfPreview?.noteId === noteId) {
      setPdfPreview(null);
      return;
    }
    setPdfLoadingId(noteId);
    try {
      const blob = await notesApi.pdf(noteId);
      setPdfPreview({ noteId, url: URL.createObjectURL(blob) });
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Could not open the original PDF.");
    } finally {
      setPdfLoadingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Notes</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Paste meeting notes, lecture notes, or any text — the AI will
            summarise and extract action items. All content comes from your own
            notes; AI-suggested points are labelled.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            className="btn-primary"
            onClick={() => {
              setCreating(true);
              setUploadOpen(false);
            }}
          >
            <Plus className="h-4 w-4" /> Create text note
          </button>
          <button
            className="btn-outline"
            onClick={() => {
              setUploadOpen((open) => !open);
              setCreating(false);
              setUploadError("");
            }}
          >
            <Upload className="h-4 w-4" /> Upload a PDF
          </button>
        </div>
      </div>

      {creating && (
        <form onSubmit={createNote} className="card space-y-3 p-5">
          <input
            className="input text-base font-semibold"
            placeholder="Note title"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            required
          />
          <textarea
            className="input min-h-48"
            placeholder="Paste content here…"
            value={newContent}
            onChange={(e) => setNewContent(e.target.value)}
            required
          />
          <div className="flex gap-2">
            <button type="submit" className="btn-primary">
              Save note
            </button>
            <button
              type="button"
              className="btn-outline"
              onClick={() => setCreating(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {uploadOpen && (
        <form onSubmit={uploadSelectedPdf} className="card space-y-4 p-5">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold">
              <Upload className="h-4 w-4 text-primary" /> Add a document
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Upload a text-based PDF to extract its contents and create a structured AI summary.
            </p>
          </div>
          <input
            ref={fileInputRef}
            className="sr-only"
            type="file"
            accept=".pdf,application/pdf"
            onChange={(event) => {
              choosePdfFile(event.target.files?.[0]);
              event.target.value = "";
            }}
          />
          <div
            className={`rounded-xl border border-dashed p-5 text-center transition-colors sm:p-8 ${
              dragging ? "border-primary bg-primary/10" : "border-border hover:border-primary/60"
            }`}
            role="region"
            aria-label="PDF drag and drop area"
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              choosePdfFile(event.dataTransfer.files[0]);
            }}
          >
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <FileText className="h-6 w-6" />
            </div>
            <p className="mt-3 text-sm font-medium">
              Drop your PDF here, or browse your files
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Text-based PDFs are supported. Scanned documents need OCR, which is not currently available.
            </p>
            <button
              type="button"
              className="btn-secondary mt-4"
              onClick={(event) => {
                event.stopPropagation();
                fileInputRef.current?.click();
              }}
            >
              <Upload className="h-4 w-4" /> Browse files
            </button>
          </div>

          {selectedFile && (
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-background/40 p-3">
              <FileText className="h-5 w-5 shrink-0 text-primary" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">{selectedFile.name}</p>
                <p className="text-xs text-muted-foreground">
                  {formatFileSize(selectedFile.size)}
                </p>
              </div>
              <button
                type="button"
                className="btn-secondary text-xs"
                onClick={() => fileInputRef.current?.click()}
              >
                Replace
              </button>
              <button
                type="button"
                className="btn-secondary p-2"
                aria-label="Remove selected PDF"
                onClick={() => {
                  setSelectedFile(null);
                  setUploadError("");
                }}
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

          {uploadError && (
            <p className="flex items-start gap-2 text-sm text-destructive" role="alert">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /> {uploadError}
            </p>
          )}

          {uploadStage && (
            <div className="space-y-2" role="status" aria-live="polite">
              <div className="flex items-center justify-between gap-2 text-sm">
                <span>
                  {uploadStage === "uploading"
                    ? "Uploading PDF…"
                    : "Upload complete. Extracting text and saving…"}
                </span>
                <span className="text-muted-foreground">
                  {Math.round(uploadProgress * 100)}%
                </span>
              </div>
              <div
                className="h-2 overflow-hidden rounded-full bg-muted"
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(uploadProgress * 100)}
              >
                <div
                  className="h-full rounded-full bg-primary transition-all duration-300"
                  style={{ width: `${Math.max(uploadProgress * 100, 3)}%` }}
                />
              </div>
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              className="btn-primary"
              disabled={!selectedFile || uploadStage !== null}
            >
              {uploadStage ? (
                <><Loader2 className="h-4 w-4 animate-spin" /> Processing…</>
              ) : (
                <><Sparkles className="h-4 w-4" /> Upload and summarize</>
              )}
            </button>
            <button
              type="button"
              className="btn-outline"
              disabled={uploadStage !== null}
              onClick={() => {
                setUploadOpen(false);
                setUploadError("");
              }}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      <div className="grid gap-4 lg:grid-cols-[270px_minmax(0,1fr)]">
        {/* Sidebar */}
        <div className="card max-h-[48vh] overflow-y-auto p-3 lg:max-h-[72vh]">
          {loading ? (
            <Spinner />
          ) : notes.length === 0 ? (
            <EmptyState
              icon={<FileText className="h-6 w-6" />}
              title="No notes yet"
              description="Create a note to get started."
            />
          ) : (
            <ul className="space-y-1.5">
              {notes.map((n) => (
                <li
                  key={n.id}
                  className={`group flex items-start gap-2 rounded-lg px-3 py-2.5 text-sm transition-colors cursor-pointer ${
                    selected?.id === n.id
                      ? "bg-primary/10 text-primary"
                      : "hover:bg-accent"
                  }`}
                  onClick={() => {
                    setSelected(n);
                    setEditing(null);
                    setSummary(null);
                    setDocumentAnswer(null);
                    setQuestion("");
                    setPdfPreview(null);
                  }}
                >
                  <FileText className="mt-0.5 h-4 w-4 shrink-0" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{n.title}</p>
                    <p className="text-xs text-muted-foreground">
                      {n.is_pdf
                        ? `PDF · ${formatFileSize(n.document_size_bytes ?? 0)}`
                        : fmtDate(n.updated_at)}
                    </p>
                  </div>
                  <button
                    aria-label={`Delete ${n.title}`}
                    className="opacity-0 group-hover:opacity-100 transition-opacity"
                    onClick={(e) => {
                      e.stopPropagation();
                      remove(n.id);
                    }}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-muted-foreground hover:text-destructive" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Content */}
        <div className="space-y-4">
          {selected || editing ? (
            <>
              <div className="card p-5">
                {editing ? (
                  <div className="space-y-3">
                    <input
                      className="input text-base font-semibold"
                      value={editing.title}
                      onChange={(e) => setEditing({ ...editing, title: e.target.value })}
                    />
                    <textarea
                      className="input min-h-48"
                      value={editing.content}
                      onChange={(e) => setEditing({ ...editing, content: e.target.value })}
                    />
                    <div className="flex gap-2">
                      <button className="btn-primary" onClick={saveEdit}>
                        <Save className="h-4 w-4" /> Save
                      </button>
                      <button className="btn-outline" onClick={() => setEditing(null)}>
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <h2 className="break-words text-lg font-semibold">{selected!.title}</h2>
                        {selected!.is_pdf && (
                          <p className="mt-1 text-xs text-muted-foreground">
                            {selected!.document_filename} ·{" "}
                            {formatFileSize(selected!.document_size_bytes ?? 0)}
                          </p>
                        )}
                      </div>
                      <div className="flex gap-1.5">
                        {!selected!.is_pdf && (
                          <button
                            className="btn-secondary p-2"
                            aria-label="Edit note"
                            onClick={() => setEditing({ ...selected! })}
                          >
                            <Pencil className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                    </div>
                    {selected!.is_pdf ? (
                      <div className="mt-4 space-y-3">
                        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-background/30 p-3">
                          <FileText className="h-5 w-5 shrink-0 text-primary" />
                          <p className="min-w-0 flex-1 truncate text-sm font-medium">
                            {selected!.document_filename}
                          </p>
                          <button
                            className="btn-secondary text-xs"
                            disabled={pdfLoadingId === selected!.id}
                            onClick={() => togglePdfPreview(selected!.id)}
                          >
                            {pdfLoadingId === selected!.id ? (
                              <Loader2 className="h-4 w-4 animate-spin" />
                            ) : pdfPreview?.noteId === selected!.id ? (
                              <X className="h-4 w-4" />
                            ) : (
                              <Eye className="h-4 w-4" />
                            )}
                            {pdfPreview?.noteId === selected!.id ? "Hide preview" : "View PDF"}
                          </button>
                          {pdfPreview?.noteId === selected!.id && (
                            <a
                              className="btn-outline text-xs"
                              href={pdfPreview.url}
                              download={selected!.document_filename ?? "document.pdf"}
                            >
                              <Download className="h-4 w-4" /> Download
                            </a>
                          )}
                        </div>
                        {pdfPreview?.noteId === selected!.id && (
                          <iframe
                            className="h-[520px] w-full rounded-lg border border-border bg-background"
                            src={pdfPreview.url}
                            title={`Preview of ${selected!.document_filename ?? "PDF"}`}
                          />
                        )}
                      </div>
                    ) : (
                      <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed">
                        {selected!.content}
                      </p>
                    )}
                  </>
                )}
              </div>

              {selected!.is_pdf ? (
                <div className="card space-y-5 p-5">
                  <div>
                    <h3 className="flex items-center gap-2 text-sm font-semibold">
                      <Sparkles className="h-4 w-4 text-primary" /> AI document summary
                    </h3>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Generated from the extracted text of this PDF.
                    </p>
                  </div>

                  {processingPdfId === selected!.id && (
                    <div className="flex items-center gap-2 rounded-lg border border-border bg-background/30 p-3 text-sm" role="status">
                      <Loader2 className="h-4 w-4 animate-spin text-primary" />
                      Reading the document and preparing its structured summary…
                    </div>
                  )}

                  {!selected!.document_summary && processingPdfId !== selected!.id && (
                    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-background/30 p-4">
                      <div className="flex items-start gap-2">
                        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                        <p className="text-sm text-muted-foreground">
                          The PDF is saved. Generate its summary using your configured AI provider.
                        </p>
                      </div>
                      <button
                        className="btn-primary"
                        disabled={processingPdfId !== null}
                        onClick={() => summarisePdf(selected!.id)}
                      >
                        <RefreshCw className="h-4 w-4" /> Generate summary
                      </button>
                    </div>
                  )}

                  {selected!.document_summary && (
                    <div className="space-y-5">
                      <section>
                        <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                          Document overview
                        </p>
                        <p className="mt-2 text-sm leading-relaxed">
                          {selected!.document_summary.overview}
                        </p>
                      </section>
                      <section>
                        <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                          Main summary
                        </p>
                        <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed">
                          {selected!.document_summary.summary}
                        </p>
                      </section>
                      {selected!.document_summary.important_points.length > 0 && (
                        <section>
                          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                            Important points
                          </p>
                          <ul className="mt-2 space-y-2 text-sm">
                            {selected!.document_summary.important_points.map((point, index) => (
                              <li key={index} className="flex items-start gap-2">
                                <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                                {point}
                              </li>
                            ))}
                          </ul>
                        </section>
                      )}
                      {selected!.document_summary.key_takeaways.length > 0 && (
                        <section>
                          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                            Key takeaways
                          </p>
                          <ul className="mt-2 space-y-2 text-sm">
                            {selected!.document_summary.key_takeaways.map((item, index) => (
                              <li key={index} className="flex items-start gap-2">
                                <CheckSquare className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                                {item}
                              </li>
                            ))}
                          </ul>
                        </section>
                      )}
                      {selected!.document_summary.action_items.length > 0 && (
                        <section>
                          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                            Action items
                          </p>
                          <ul className="mt-2 space-y-2 text-sm">
                            {selected!.document_summary.action_items.map((item, index) => (
                              <li key={index} className="flex items-start gap-2">
                                <CheckSquare className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                                {item}
                              </li>
                            ))}
                          </ul>
                          <button
                            className="btn-secondary mt-3 text-xs"
                            onClick={() => convertToTasks(selected!.document_summary!.action_items)}
                          >
                            <Plus className="h-3.5 w-3.5" /> Convert action items to tasks
                          </button>
                        </section>
                      )}
                      {selected!.document_summary.deadlines.length > 0 && (
                        <section>
                          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                            Deadlines mentioned
                          </p>
                          <ul className="mt-2 space-y-2 text-sm">
                            {selected!.document_summary.deadlines.map((deadline, index) => (
                              <li key={index} className="flex items-start gap-2">
                                <span className="mt-0.5 h-2 w-2 shrink-0 rounded-full bg-primary" />
                                {deadline}
                              </li>
                            ))}
                          </ul>
                        </section>
                      )}
                    </div>
                  )}

                  <section className="border-t border-border pt-5">
                    <h4 className="flex items-center gap-2 text-sm font-semibold">
                      <MessageCircle className="h-4 w-4 text-primary" />
                      Ask AI about this document
                    </h4>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Answers use the extracted PDF text and include supporting quotes when found.
                    </p>
                    <form className="mt-3 space-y-2" onSubmit={askAboutPdf}>
                      <textarea
                        className="input min-h-20"
                        placeholder="Ask a question about this PDF…"
                        value={question}
                        maxLength={1000}
                        onChange={(event) => setQuestion(event.target.value)}
                        required
                      />
                      <button
                        className="btn-primary"
                        type="submit"
                        disabled={!question.trim() || askingQuestion}
                      >
                        {askingQuestion ? (
                          <><Loader2 className="h-4 w-4 animate-spin" /> Checking the document…</>
                        ) : (
                          <><MessageCircle className="h-4 w-4" /> Ask AI</>
                        )}
                      </button>
                    </form>
                    {documentAnswer && (
                      <div className="mt-4 rounded-lg border border-border bg-background/30 p-4" aria-live="polite">
                        <p className="text-sm leading-relaxed">{documentAnswer.answer}</p>
                        {documentAnswer.evidence.length > 0 && (
                          <div className="mt-3 space-y-2">
                            <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                              Supporting passages
                            </p>
                            {documentAnswer.evidence.map((evidence, index) => (
                              <blockquote
                                key={`${evidence.page}-${index}`}
                                className="border-l-2 border-primary/70 pl-3 text-xs text-muted-foreground"
                              >
                                <span className="mb-1 block font-medium text-foreground">
                                  Page {evidence.page}
                                </span>
                                “{evidence.quote}”
                              </blockquote>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </section>
                </div>
              ) : (
              <div className="card p-5">
                <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold">
                  <Sparkles className="h-4 w-4 text-primary" /> AI Analysis
                </h3>

                <div className="flex items-center gap-2">
                  <button
                    className="btn-primary"
                    onClick={summarise}
                    disabled={summarising}
                  >
                    {summarising ? "Analysing…" : "Summarise"}
                  </button>
                  <button
                    className="btn-secondary"
                    onClick={() => setShowRawInput((s) => !s)}
                  >
                    {showRawInput ? "Use selected note" : "Paste custom text"}
                  </button>
                </div>

                {showRawInput && (
                  <textarea
                    className="input mt-3 min-h-32"
                    placeholder="Paste raw notes to summarise…"
                    value={rawText}
                    onChange={(e) => setRawText(e.target.value)}
                  />
                )}

                {summary && (
                  <div className="mt-4 space-y-4">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        Summary (extracted from your notes)
                      </p>
                      <p className="mt-2 text-sm">{summary.summary}</p>
                    </div>

                    {summary.key_points.length > 0 && (
                      <div>
                        <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                          Key points
                        </p>
                        <ul className="mt-2 space-y-1 text-sm">
                          {summary.key_points.map((kp, i) => (
                            <li key={i} className="flex items-start gap-2">
                              <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                              {kp}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {summary.action_items.length > 0 && (
                      <div>
                        <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                          Action items (from your notes)
                        </p>
                        <ul className="mt-2 space-y-1 text-sm">
                          {summary.action_items.map((item, i) => (
                            <li key={i} className="flex items-start gap-2">
                              <CheckSquare className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                              {item}
                            </li>
                          ))}
                        </ul>
                        <button
                          className="btn-secondary mt-3 text-xs"
                          onClick={() => convertToTasks(summary.action_items)}
                        >
                          <Plus className="h-3.5 w-3.5" /> Convert all to tasks
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
              )}
            </>
          ) : (
            <EmptyState
              icon={<FileText className="h-7 w-7" />}
              title="Select a note"
              description="Choose a note from the sidebar, or create a new one to summarise it with AI."
            />
          )}
        </div>
      </div>
    </div>
  );
}
