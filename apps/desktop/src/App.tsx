import { useCallback, useEffect, useRef, useState } from "react";
import { Alignment, Fit, Layout, useRive } from "@rive-app/react-canvas";
import "./styles.css";

const riveSource = import.meta.env.VITE_BLOB_RIVE_URL ?? "/blob.riv";

type Message = {
  id: string;
  role: "user" | "blob";
  text: string;
};

type RecordingState = "idle" | "recording" | "processing";

export default function App() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [recordingState, setRecordingState] = useState<RecordingState>("idle");
  const [caption, setCaption] = useState("listening");
  const [statusText, setStatusText] = useState("listening");
  const [apiReady, setApiReady] = useState<boolean | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const { RiveComponent } = useRive({
    src: riveSource,
    autoplay: true,
    layout: new Layout({ fit: Fit.Contain, alignment: Alignment.Center })
  });

  useEffect(() => {
    window.blobDesktop
      .getJson("/health")
      .then(() => setApiReady(true))
      .catch(() => setApiReady(false));
  }, []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  const addMessage = useCallback((role: "user" | "blob", text: string) => {
    setMessages((prev) => [
      ...prev,
      { id: `${Date.now()}-${Math.random()}`, role, text }
    ]);
  }, []);

  const sendText = useCallback(
    async (text: string) => {
      if (!text.trim()) return;
      addMessage("user", text);
      setStatusText("thinking");
      setCaption("thinking");
      try {
        const response = await window.blobDesktop.postJson<BlobApiResponse>(
          "/v1/message",
          { text }
        );
        addMessage("blob", response.speech || response.error || "…");
        setCaption(response.caption || "listening");
        setStatusText(response.face_state || "listening");
      } catch (err) {
        addMessage("blob", "I couldn't reach the server.");
        setCaption("offline");
        setStatusText("error");
      }
    },
    [addMessage]
  );

  const startRecording = useCallback(async () => {
    if (recordingState !== "idle") return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream, {
        mimeType: MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
          ? "audio/webm;codecs=opus"
          : "audio/webm"
      });
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      mediaRecorderRef.current = recorder;
      recorder.start(100);
      setRecordingState("recording");
      setCaption("listening…");
    } catch {
      addMessage("blob", "Microphone access denied. Check your browser permissions.");
    }
  }, [recordingState, addMessage]);

  const stopRecording = useCallback(async () => {
    if (recordingState !== "recording") return;
    const recorder = mediaRecorderRef.current;
    if (!recorder) return;

    setRecordingState("processing");
    setCaption("processing…");

    await new Promise<void>((resolve) => {
      recorder.onstop = () => resolve();
      recorder.stop();
    });

    recorder.stream.getTracks().forEach((t) => t.stop());

    const blob = new Blob(chunksRef.current, { type: "audio/webm" });
    if (blob.size < 500) {
      setRecordingState("idle");
      setCaption("listening");
      return;
    }

    const arrayBuffer = await blob.arrayBuffer();
    try {
      const response = await window.blobDesktop.postAudio<BlobApiResponse>(
        "/v1/audio/message",
        arrayBuffer
      );
      if (response.transcript) {
        addMessage("user", response.transcript);
      }
      addMessage("blob", response.speech || response.error || "…");
      setCaption(response.caption || "listening");
      setStatusText(response.face_state || "listening");
    } catch (err) {
      addMessage("blob", "Audio processing failed. Make sure the server has OPENAI_API_KEY set.");
      setCaption("error");
    }
    setRecordingState("idle");
  }, [recordingState, addMessage]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.code === "Space" && e.type === "keydown" && !e.repeat) {
        e.preventDefault();
        void startRecording();
      }
      if (e.code === "Space" && e.type === "keyup") {
        e.preventDefault();
        void stopRecording();
      }
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("keyup", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("keyup", onKey);
    };
  }, [startRecording, stopRecording]);

  const micLabel =
    recordingState === "recording"
      ? "release to send"
      : recordingState === "processing"
        ? "processing…"
        : "hold to speak";

  const dotClass =
    apiReady === false
      ? "status-dot status-dot-error"
      : recordingState === "recording"
        ? "status-dot status-dot-recording"
        : "status-dot status-dot-ready";

  return (
    <main className="overlay-shell" aria-label="Blob desktop">
      <section className="blob-orb" aria-label={`Blob is ${statusText}`}>
        <div className="rive-stage" aria-hidden="true">
          <RiveComponent />
        </div>
        <div className={dotClass} />
      </section>

      <section className="caption-row">
        <span className="caption-label">{caption}</span>
      </section>

      <section className="conversation" ref={scrollRef} aria-live="polite">
        {messages.length === 0 && (
          <p className="conversation-empty">
            {apiReady === false
              ? "Server offline — start the Blob API first."
              : "Hold space or the mic button to speak."}
          </p>
        )}
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`bubble bubble-${msg.role}`}
          >
            {msg.text}
          </div>
        ))}
      </section>

      <nav className="controls" aria-label="Controls">
        <button
          type="button"
          className={`mic-btn ${recordingState === "recording" ? "mic-btn--active" : ""}`}
          onMouseDown={() => void startRecording()}
          onMouseUp={() => void stopRecording()}
          onTouchStart={(e) => { e.preventDefault(); void startRecording(); }}
          onTouchEnd={(e) => { e.preventDefault(); void stopRecording(); }}
          aria-label={micLabel}
          disabled={recordingState === "processing"}
        >
          {recordingState === "recording" ? "●" : "○"}
        </button>
        <button
          type="button"
          className="ctrl-btn"
          onClick={() => void window.blobDesktop.closeWindow()}
          aria-label="Close"
        >
          ✕
        </button>
      </nav>
    </main>
  );
}
