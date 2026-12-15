import { useEffect, useRef, useState } from "react";

import { deleteDocument, deleteSource, getKnowledge, uploadDocument } from "../lib/api.js";
import { fileSize, timeAgo } from "../lib/format.js";
import { DEFAULT_PAGE_SIZE } from "../lib/paging.js";
import { useAsync } from "../lib/useAsync.js";
import Pager from "./Pager.jsx";

const STATUS = {
  queued: { label: "Waiting", tone: "neutral" },
  processing: { label: "Processing…", tone: "warn" },
  done: { label: "Ready", tone: "good" },
  failed: { label: "Failed", tone: "bad" },
};

const KINDS = {
  website: { label: "Website page", filter: "Website pages" },
  upload: { label: "Uploaded PDF", filter: "Uploaded PDFs (dashboard)" },
  file: { label: "PDF file", filter: "PDF files (command line)" },
};

const isHttps = (value) => typeof value === "string" && value.startsWith("https://");

export default function Documents({ maxUploadMb = 20 }) {
  const [view, setView] = useState({ skip: 0, limit: DEFAULT_PAGE_SIZE });
  const [kind, setKind] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const { data, loading, error, reload } = useAsync(
    () => getKnowledge({ skip: view.skip, limit: view.limit, kind, q: query }),
    [view.skip, view.limit, kind, query],
  );
  const [file, setFile] = useState(null);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const inputRef = useRef(null);

  // Wait until the user stops typing before searching.
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(search.trim());
      setView((v) => ({ ...v, skip: 0 }));
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  // While an upload is being processed, check again every few seconds.
  const working = data?.items.some((row) => row.status === "queued" || row.status === "processing");
  useEffect(() => {
    if (!working) return undefined;
    const timer = setInterval(reload, 3000);
    return () => clearInterval(timer);
  }, [working, reload]);

  async function submit(event) {
    event.preventDefault();
    if (!file || busy) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setMessage("Please choose a PDF file.");
      return;
    }
    if (file.size > maxUploadMb * 1024 * 1024) {
      setMessage(`That file is larger than ${maxUploadMb} MB.`);
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      await uploadDocument(file, title.trim());
      setFile(null);
      setTitle("");
      if (inputRef.current) inputRef.current.value = "";
      setKind("");
      setView((v) => ({ ...v, skip: 0 })); // the newest upload is the first row
      reload();
    } catch (e) {
      setMessage(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function remove(row) {
    const what = row.kind === "website" ? "this page" : `"${row.title}"`;
    if (!window.confirm(`Remove ${what} from the knowledge base? The bot will stop using it.`)) return;
    setMessage("");
    try {
      if (row.kind === "upload") await deleteDocument(row.id);
      else await deleteSource(row.prefix);
      reload();
    } catch (e) {
      setMessage(e.message);
    }
  }

  const summary = data?.summary;

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>Knowledge base</h2>
          <p className="muted">
            Everything the bot can answer from: website pages (from the crawler script), PDFs uploaded here, and PDFs
            added with the command-line script. Upload a PDF and the bot can answer from it within a minute or two. PDFs
            must contain real text (scanned images are not read), up to {maxUploadMb} MB. Only upload content you have
            the right to use.
          </p>
        </div>
        <button type="button" className="btn small" onClick={reload}>
          Refresh
        </button>
      </div>

      <form className="upload" onSubmit={submit}>
        <div className="field">
          <label htmlFor="pdf-file">PDF file</label>
          <input
            id="pdf-file"
            ref={inputRef}
            type="file"
            accept="application/pdf,.pdf"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </div>
        <div className="field grow">
          <label htmlFor="pdf-title">Title (optional)</label>
          <input
            id="pdf-title"
            value={title}
            maxLength={150}
            placeholder="Shown to visitors as the source name"
            onChange={(e) => setTitle(e.target.value)}
          />
        </div>
        <button type="submit" className="btn primary" disabled={!file || busy}>
          {busy ? "Uploading…" : "Upload"}
        </button>
      </form>

      {summary && (
        <p className="kb-summary muted">
          {summary.website.toLocaleString()} website page{summary.website === 1 ? "" : "s"} ·{" "}
          {summary.upload.toLocaleString()} uploaded PDF{summary.upload === 1 ? "" : "s"} ·{" "}
          {summary.file.toLocaleString()} PDF file{summary.file === 1 ? "" : "s"} · {summary.chunks.toLocaleString()}{" "}
          chunks in total
        </p>
      )}

      <div className="filters">
        <label className="visually-hidden" htmlFor="kb-search">
          Search the knowledge base
        </label>
        <input
          id="kb-search"
          type="search"
          placeholder="Search by title or web address…"
          value={search}
          maxLength={100}
          onChange={(e) => setSearch(e.target.value)}
        />
        <label className="visually-hidden" htmlFor="kb-kind">
          Filter by source
        </label>
        <select
          id="kb-kind"
          value={kind}
          onChange={(e) => {
            setKind(e.target.value);
            setView((v) => ({ ...v, skip: 0 }));
          }}
        >
          <option value="">All sources</option>
          {Object.entries(KINDS).map(([value, { filter }]) => (
            <option key={value} value={value}>
              {filter}
            </option>
          ))}
        </select>
      </div>

      {message && (
        <p className="notice error" role="alert">
          {message}
        </p>
      )}
      {error && <p className="notice error">{error.message}</p>}
      {data?.error && <p className="notice error">{data.error}</p>}
      {loading && !data && <p className="muted">Loading…</p>}
      {data && data.total === 0 && (
        <p className="empty">
          {kind || query
            ? "Nothing matches."
            : "The knowledge base is empty. Run the website crawler script or upload a PDF."}
        </p>
      )}

      {data && data.items.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Source</th>
                <th>Title</th>
                <th>Status</th>
                <th className="num">Pages</th>
                <th className="num">Chunks</th>
                <th>Added</th>
                <th>
                  <span className="visually-hidden">Remove</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((row) => {
                const status = STATUS[row.status] ?? STATUS.failed;
                const busyRow = row.status === "queued" || row.status === "processing";
                const removable = row.kind === "upload" || Boolean(row.prefix);
                return (
                  <tr key={row.key}>
                    <td>
                      <span className={`badge kind-${row.kind}`}>{KINDS[row.kind]?.label ?? row.kind}</span>
                    </td>
                    <td>
                      <strong>{row.title}</strong>
                      <div className="muted small-text kb-location">
                        {row.kind === "website" && isHttps(row.location) ? (
                          <a href={row.location} target="_blank" rel="noopener noreferrer">
                            {row.location}
                          </a>
                        ) : (
                          row.location
                        )}
                        {row.size_bytes ? ` · ${fileSize(row.size_bytes)}` : ""}
                      </div>
                    </td>
                    <td>
                      <span className={`badge ${status.tone}`}>{status.label}</span>
                      {row.status === "failed" && row.error && <div className="small-text error-text">{row.error}</div>}
                    </td>
                    <td className="num">{row.pages || "–"}</td>
                    <td className="num">{row.chunks || "–"}</td>
                    <td>{row.added ? timeAgo(row.added) : "–"}</td>
                    <td>
                      <button
                        type="button"
                        className="btn small danger"
                        disabled={busyRow || !removable}
                        title={removable ? undefined : "Added before tracking was introduced: remove it in Atlas"}
                        onClick={() => remove(row)}
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {data && data.total > 0 && <Pager id="kb" {...view} total={data.total} onChange={setView} />}
    </section>
  );
}
