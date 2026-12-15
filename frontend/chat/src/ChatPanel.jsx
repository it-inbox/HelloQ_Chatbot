import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { ApiError, createChatClient } from "./client.js";
import Icon from "./icons.jsx";
import Markdown from "./Markdown.jsx";
import Orb from "./Orb.jsx";
import { IMAGE_TYPES, formatTime, imageProblem, isHttpsUrl, isYoutubeId, titleParts } from "./util.js";

export const DEFAULT_WELCOME = "Get instant help and support with any HelloQ feature, setting or problem.";
export const DEFAULT_HERO_TITLE = "Hi, I'm **Qbot**. Ask me about **HelloQ**.";
export const DEFAULT_STARTERS = [
  "How do I report someone?",
  "What does Premium include?",
  "How do I delete my account?",
];
const MAX_INPUT_HEIGHT = 120; // px; the box grows with the text up to this height
export const DEFAULT_NOTICE =
  "I can help with features, settings and troubleshooting. Please don't share passwords or " +
  "payment details. Messages are kept briefly so I can follow the conversation.";

const MAX_RECORDING_MS = 60_000;
const STATUS = {
  ready: "● Connected",
  notReady: "⚠ Not configured",
  offline: "● Offline",
  checking: "Checking…",
};

let nextId = 1;
const message = (fields) => ({ id: nextId++, time: new Date(), ...fields });

function Sources({ sources }) {
  const items = (sources || []).slice(0, 5).filter((s) => s.type === "document" || isHttpsUrl(s.url));
  if (!items.length) return null;
  return (
    <div className="hq-sources">
      <strong>Sources</strong>
      <ul>
        {items.map((s, i) => {
          const label = s.title || (s.type === "document" ? "Document" : s.url);
          return (
            <li key={i}>
              {s.type === "document" ? (
                <span>{s.page != null ? `${label} · page ${s.page}` : label}</span>
              ) : (
                <a href={s.url} target="_blank" rel="noopener noreferrer">
                  {s.type === "web" ? `${label} (external)` : label}
                </a>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function Video({ video }) {
  if (!video || !isHttpsUrl(video.url) || !video.title || !isYoutubeId(video.video_id)) return null;
  return (
    <a
      className="hq-video"
      href={video.url}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={`Watch "${video.title}" on YouTube`}
    >
      <span className="hq-video-label">▶ Recommended video</span>
      <span className="hq-video-row">
        <span className="hq-video-thumb">
          <img src={`https://img.youtube.com/vi/${video.video_id}/hqdefault.jpg`} alt="" loading="lazy" />
          <span className="hq-video-play" aria-hidden="true">▶</span>
        </span>
        <span className="hq-video-text">
          <strong>{video.title}</strong>
          <span>{video.description || "Learn more about this HelloQ feature."}</span>
        </span>
      </span>
    </a>
  );
}

/**
 * The HelloQ chat: header, messages, composer (text, screenshot, voice) and, under the latest
 * answer, small copy and read-aloud buttons. It fills whatever box you put it in, so give the
 * parent a height.
 *
 * It opens on a welcome screen (the orb, a short title, a few one-click starter questions and the
 * message bar). After the first message it becomes the normal chat.
 *
 * Props: apiBase ("" = same site as the backend), logoUrl (replaces the orb), title, subtitle,
 * welcome (the line under the orb), heroTitle (**bold** words are coloured), hello (the speech
 * bubble), starters (up to 3 questions; [] hides them), notice (false hides it), onClose (shows an
 * × button), autoFocusKey (change it to focus the box),
 * camera (true shows the camera button next to the attach button; hidden by default),
 * showSources (true lists the knowledge-base sources under answers; hidden by default).
 */
export default function ChatPanel({
  apiBase = "",
  logoUrl,
  title = "Qbot",
  subtitle = "HelloQ Support",
  welcome = DEFAULT_WELCOME,
  heroTitle = DEFAULT_HERO_TITLE,
  hello = "Hello!",
  starters = DEFAULT_STARTERS,
  notice = DEFAULT_NOTICE,
  camera = false,
  showSources = false,
  onClose,
  autoFocusKey,
  className = "",
}) {
  const client = useMemo(() => createChatClient(apiBase), [apiBase]);

  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("checking");
  const [image, setImage] = useState(null); // data URL
  const [cameraOpen, setCameraOpen] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [speech, setSpeech] = useState({ id: null, state: "" }); // which answer is loading / playing
  const [copiedId, setCopiedId] = useState(null);

  const endRef = useRef(null);
  const textRef = useRef(null);
  const fileRef = useRef(null);
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const recorderRef = useRef(null);
  const audioRef = useRef(null);
  const speechRef = useRef(null); // the read-aloud request in flight, so a second click can cancel it

  const notify = (text) => setMessages((m) => [...m, message({ role: "bot", text, error: true })]);

  useEffect(() => {
    let alive = true;
    client.checkReady().then((ready) => {
      if (alive) setStatus(ready === null ? "offline" : ready ? "ready" : "notReady");
    });
    return () => {
      alive = false;
    };
  }, [client]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages, busy]);

  useEffect(() => {
    if (autoFocusKey !== undefined) textRef.current?.focus();
  }, [autoFocusKey]);

  // The message box grows with the text, then scrolls.
  useLayoutEffect(() => {
    const box = textRef.current;
    if (!box) return;
    box.style.height = "auto";
    box.style.height = `${Math.min(box.scrollHeight, MAX_INPUT_HEIGHT)}px`;
  }, [input]);

  useEffect(() => {
    if (cameraOpen && videoRef.current) videoRef.current.srcObject = streamRef.current;
  }, [cameraOpen]);

  // Release the camera, microphone and audio if the chat goes away.
  useEffect(
    () => () => {
      streamRef.current?.getTracks().forEach((t) => t.stop());
      recorderRef.current?.stream?.getTracks().forEach((t) => t.stop());
      audioRef.current?.pause();
    },
    [],
  );

  // ---- screenshot ----
  function attach(file) {
    if (!file) return;
    const problem = imageProblem(file);
    if (problem) return notify(problem);
    const reader = new FileReader();
    reader.onload = () => setImage(String(reader.result));
    reader.onerror = () => notify("Could not read that image.");
    reader.readAsDataURL(file);
  }

  function pickImage(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    attach(file);
  }

  // ---- camera ----
  function stopCamera() {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setCameraOpen(false);
  }

  async function openCamera() {
    try {
      streamRef.current = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      setCameraOpen(true);
    } catch (error) {
      notify(`Camera unavailable: ${error.message}`);
    }
  }

  function snap() {
    const video = videoRef.current;
    if (!video) return;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    canvas.toBlob(
      (blob) => blob && attach(new File([blob], "camera.jpg", { type: "image/jpeg" })),
      "image/jpeg",
      0.85,
    );
    stopCamera();
  }

  // ---- voice ----
  async function toggleMic() {
    const active = recorderRef.current;
    if (active && active.state === "recording") {
      active.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks = [];
      const recorder = new MediaRecorder(stream);
      recorderRef.current = recorder;
      const timer = setTimeout(() => recorder.state === "recording" && recorder.stop(), MAX_RECORDING_MS);
      recorder.ondataavailable = (event) => chunks.push(event.data);
      recorder.onstop = async () => {
        clearTimeout(timer);
        stream.getTracks().forEach((t) => t.stop());
        setRecording(false);
        setTranscribing(true);
        try {
          const text = await client.transcribe(new Blob(chunks, { type: recorder.mimeType || "audio/webm" }));
          setInput(text);
          textRef.current?.focus();
        } catch (error) {
          notify(error.message);
        } finally {
          setTranscribing(false);
        }
      };
      recorder.start();
      setRecording(true);
    } catch (error) {
      notify(`Microphone unavailable: ${error.message}`);
    }
  }

  // ---- read aloud (a click on the speaker under an answer; a second click stops it) ----
  function stopSpeaking() {
    audioRef.current?.pause();
    audioRef.current = null;
    speechRef.current = null;
    setSpeech({ id: null, state: "" });
  }

  async function readAloud(m) {
    const same = speechRef.current === m.id;
    stopSpeaking();
    if (same) return;
    speechRef.current = m.id;
    setSpeech({ id: m.id, state: "loading" });
    try {
      const url = URL.createObjectURL(await client.speak(m.text));
      if (speechRef.current !== m.id) return URL.revokeObjectURL(url); // stopped while loading
      const audio = new Audio(url);
      audio.onended = audio.onerror = () => {
        URL.revokeObjectURL(url);
        if (speechRef.current === m.id) stopSpeaking();
      };
      audioRef.current = audio;
      await audio.play();
      if (speechRef.current === m.id) setSpeech({ id: m.id, state: "playing" });
    } catch (error) {
      if (speechRef.current === m.id) stopSpeaking();
      notify(error.message);
    }
  }

  async function copyAnswer(m) {
    try {
      await navigator.clipboard.writeText(m.text);
      setCopiedId(m.id);
      setTimeout(() => setCopiedId((id) => (id === m.id ? null : id)), 1500);
    } catch {
      notify("Copy is not available in this browser.");
    }
  }

  // ---- send ----
  function submit(event) {
    event.preventDefault();
    send(input.trim());
  }

  async function send(text) {
    if (!text || busy) return;
    setInput("");
    setBusy(true);
    setMessages((m) => [...m, message({ role: "user", text })]);
    const attached = image;
    try {
      const data = await client.sendChat(text, attached);
      setImage(null);
      setMessages((m) => [
        ...m,
        message({
          role: "bot",
          answer: true,
          text: data.answer,
          sources: data.sources,
          video: data.recommended_video,
        }),
      ]);
    } catch (error) {
      const reason =
        error instanceof ApiError ? error.message : "I couldn't reach the server. Please check your connection.";
      setMessages((m) => [...m, message({ role: "bot", text: reason, error: true })]);
    } finally {
      setBusy(false);
      textRef.current?.focus();
    }
  }

  async function newChat() {
    try {
      await client.resetChat();
    } catch {
      /* clearing the screen is still useful if the server call fails */
    }
    stopSpeaking();
    setImage(null);
    setMessages([]);
    setInput("");
  }

  const started = messages.length > 0; // before the first message the welcome screen shows
  const last = messages[messages.length - 1];
  const lastAnswerId = !busy && last?.answer && !last.error ? last.id : null; // only the newest answer
  const hasText = input.trim().length > 0;

  // When the first message goes out, the welcome screen fades up and away while the chat fades in.
  const [leaving, setLeaving] = useState(false);
  const wasStarted = useRef(started);
  useLayoutEffect(() => {
    const justStarted = started && !wasStarted.current;
    wasStarted.current = started;
    if (!justStarted || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return undefined;
    setLeaving(true);
    const timer = setTimeout(() => setLeaving(false), 260);
    return () => clearTimeout(timer);
  }, [started]);

  const hero = (
    <div className={`hq-hero${leaving ? " hq-hero-out" : ""}`} aria-hidden={leaving || undefined}>
      <div className="hq-hero-main">
        <h2 className="hq-hero-title">
          {titleParts(heroTitle).map((part, i) =>
            part.accent ? (
              <span key={i} className="hq-accent">
                {part.text}
              </span>
            ) : (
              <span key={i}>{part.text}</span>
            ),
          )}
        </h2>
        <div className="hq-hero-orb">
          {hello && <span className="hq-hello">{hello}</span>}
          <Orb size="var(--hq-hero-orb)" />
          <span className="hq-orb-glow" aria-hidden="true" />
        </div>
      </div>
      <div className="hq-hero-foot">
        {welcome && <p className="hq-hero-text">{welcome}</p>}
        {starters.length > 0 && (
          <div className="hq-starters" role="group" aria-label="Suggested questions">
            {starters.slice(0, 3).map((question) => (
              <button key={question} type="button" className="hq-starter" onClick={() => send(question)} disabled={busy}>
                <span>{question}</span>
                <Icon name="arrow" size={16} />
              </button>
            ))}
          </div>
        )}
        {notice && <p className="hq-hero-notice">{notice}</p>}
      </div>
    </div>
  );

  return (
    <section
      className={`hq-chat${started ? "" : " hq-welcome-mode"} ${className}`.trim()}
      aria-label={`${title} chat`}
    >
      <header className="hq-header">
        <div className="hq-brand">
          {logoUrl ? <img className="hq-logo" src={logoUrl} alt="" /> : <Orb size={42} className="hq-brand-orb" />}
          <div className="hq-brand-text">
            <h2>{title}</h2>
            <p>{subtitle}</p>
          </div>
        </div>
        <div className="hq-actions">
          {started && (
            <button type="button" className="hq-pill" onClick={newChat} disabled={busy}>
              New chat
            </button>
          )}
          <span className="hq-status" role="status" data-state={status} title={STATUS[status].replace(/^[●⚠] /, "")}>
            {STATUS[status]}
          </span>
          {onClose && (
            <button type="button" className="hq-close" onClick={onClose} aria-label="Close chat">
              ×
            </button>
          )}
        </div>
      </header>

      {started && notice && <div className="hq-notice">{notice}</div>}

      {!started ? (
        hero
      ) : (
        <div className="hq-messages" role="log" aria-live="polite" aria-label="Conversation">
          {messages.map((m) => (
            <div key={m.id} className={`hq-row ${m.role === "user" ? "hq-row-user" : "hq-row-bot"}`}>
              {m.role === "bot" && <Orb size={30} className="hq-avatar" />}
              <article className={`hq-msg ${m.role === "user" ? "hq-user" : "hq-bot"}${m.error ? " hq-error" : ""}`}>
                <div className="hq-meta">
                  {m.role === "bot" && <strong>{title}</strong>}
                  <time>{formatTime(m.time)}</time>
                </div>
                {m.role === "bot" ? <Markdown text={m.text} /> : <div className="hq-md"><p>{m.text}</p></div>}
                {m.role === "bot" && !m.error && (
                  <>
                    {showSources && <Sources sources={m.sources} />}
                    <Video video={m.video} />
                  </>
                )}
                {m.id === lastAnswerId && (
                  <div className="hq-msg-actions">
                    <button
                      type="button"
                      className={`hq-act${speech.id === m.id ? " hq-act-on" : ""}`}
                      onClick={() => readAloud(m)}
                      aria-label={speech.id === m.id ? "Stop reading" : "Read this answer aloud"}
                      title={speech.id === m.id ? "Stop" : "Read aloud"}
                    >
                      <Icon
                        size={16}
                        name={speech.id !== m.id ? "speaker" : speech.state === "loading" ? "spinner" : "stop"}
                      />
                    </button>
                    <button
                      type="button"
                      className="hq-act"
                      onClick={() => copyAnswer(m)}
                      aria-label="Copy this answer"
                      title={copiedId === m.id ? "Copied" : "Copy"}
                    >
                      <Icon size={16} name={copiedId === m.id ? "check" : "copy"} />
                    </button>
                  </div>
                )}
              </article>
            </div>
          ))}
          {busy && (
            <div className="hq-row hq-row-bot">
              <Orb size={30} className="hq-avatar" />
              <article className="hq-msg hq-bot" aria-busy="true">
                <span className="hq-typing" aria-label="The assistant is typing">
                  <i />
                  <i />
                  <i />
                </span>
              </article>
            </div>
          )}
          <div ref={endRef} />
        </div>
      )}
      {started && leaving && hero}

      {image && (
        <div className="hq-preview">
          <img src={image} alt="Selected screenshot" />
          <button type="button" className="hq-btn" onClick={() => setImage(null)}>
            Remove image ×
          </button>
        </div>
      )}

      {cameraOpen && (
        <div className="hq-camera">
          <video ref={videoRef} autoPlay playsInline muted />
          <div>
            <button type="button" className="hq-btn" onClick={snap}>
              Capture
            </button>
            <button type="button" className="hq-btn" onClick={stopCamera}>
              Close camera
            </button>
          </div>
        </div>
      )}

      <form className="hq-form" onSubmit={submit}>
        <input ref={fileRef} type="file" accept={IMAGE_TYPES.join(",")} onChange={pickImage} hidden />
        <button
          type="button"
          className="hq-iconbtn"
          onClick={() => fileRef.current?.click()}
          aria-label="Attach a screenshot"
          title="Attach a screenshot"
        >
          <Icon name="clip" />
        </button>
        {camera && (
          <button
            type="button"
            className="hq-iconbtn"
            onClick={openCamera}
            disabled={cameraOpen}
            aria-label="Take a photo"
            title="Take a photo"
          >
            <Icon name="camera" />
          </button>
        )}
        <label className="hq-visually-hidden" htmlFor="hq-message">
          Your question
        </label>
        <div className="hq-field">
          <textarea
            id="hq-message"
            ref={textRef}
            rows={1}
            maxLength={4000}
            value={input}
            placeholder="Write your message"
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                e.currentTarget.form.requestSubmit();
              }
            }}
          />
        </div>
        {hasText || busy ? (
          <button type="submit" className="hq-iconbtn hq-send" disabled={busy} aria-label="Send message" title="Send">
            <Icon name="send" />
          </button>
        ) : (
          <button
            type="button"
            className={`hq-iconbtn${recording ? " hq-recording" : ""}`}
            onClick={toggleMic}
            disabled={transcribing}
            aria-label={recording ? "Stop recording" : "Speak your question"}
            title={recording ? "Stop recording" : "Speak"}
          >
            <Icon name={transcribing ? "spinner" : recording ? "stop" : "mic"} />
          </button>
        )}
      </form>
    </section>
  );
}
