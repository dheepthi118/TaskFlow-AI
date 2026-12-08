import React, { useEffect, useState } from "react";
import { createNote, listNotes, summarizeNote } from "../services/api";

export default function NotesPanel() {
  const [notes, setNotes] = useState([]);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [tagsInput, setTagsInput] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState("");

  async function loadNotes(q = searchQuery) {
    try {
      setError("");
      const data = await listNotes({ q: q.trim() || undefined });
      setNotes(Array.isArray(data) ? data : []);
    } catch (err) {
      setError(err.message || "Failed to load notes");
    }
  }

  useEffect(() => {
    loadNotes("");
  }, []);

  async function handleCreate(e) {
    e.preventDefault();
    if (!title.trim() || !content.trim()) return;
    const tags = tagsInput
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
    try {
      setError("");
      await createNote({ title: title.trim(), content: content.trim(), tags });
      setTitle("");
      setContent("");
      setTagsInput("");
      await loadNotes();
    } catch (err) {
      setError(err.message || "Failed to create note");
    }
  }

  async function handleSummarize(noteId) {
    try {
      setBusyId(noteId);
      setError("");
      await summarizeNote(noteId, { max_bullet_points: 5, extract_action_items: true });
      await loadNotes();
    } catch (err) {
      setError(err.message || "Failed to summarize note");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section aria-label="Notes">
      <h2>Notes</h2>
      {error && <p role="alert">{error}</p>}

      <div>
        <input
          type="search"
          placeholder="Search notes..."
          value={searchQuery}
          onChange={(e) => {
            setSearchQuery(e.target.value);
            loadNotes(e.target.value);
          }}
        />
      </div>

      <form onSubmit={handleCreate}>
        <input
          type="text"
          placeholder="Note title"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          required
        />
        <textarea
          placeholder="Write note content..."
          value={content}
          onChange={(e) => setContent(e.target.value)}
          rows={3}
          required
        />
        <input
          type="text"
          placeholder="Tags (comma-separated)"
          value={tagsInput}
          onChange={(e) => setTagsInput(e.target.value)}
        />
        <button type="submit">Save Note</button>
      </form>

      <ul>
        {notes.map((note) => (
          <li key={note.id}>
            <h3>{note.title}</h3>
            <p>{note.content}</p>
            {Array.isArray(note.tags) && note.tags.length > 0 && (
              <p>Tags: {note.tags.join(", ")}</p>
            )}
            <button
              type="button"
              disabled={busyId === note.id}
              onClick={() => handleSummarize(note.id)}
            >
              {busyId === note.id ? "Summarizing..." : "Summarize"}
            </button>
            {note.summary && (
              <div>
                <strong>Summary:</strong>
                <p>{note.summary}</p>
                {Array.isArray(note.key_points) && note.key_points.length > 0 && (
                  <ul>
                    {note.key_points.map((pt, idx) => (
                      <li key={idx}>{pt}</li>
                    ))}
                  </ul>
                )}
                {Array.isArray(note.action_items) && note.action_items.length > 0 && (
                  <div>
                    <strong>Action Items:</strong>
                    <ul>
                      {note.action_items.map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
