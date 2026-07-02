import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Alignment, Fit, Layout, useRive } from "@rive-app/react-canvas";
import "./styles.css";

const faceRenderer =
  import.meta.env.VITE_BLOB_FACE_RENDERER?.trim().toLowerCase() ?? "rive";
const riveSource = import.meta.env.VITE_BLOB_RIVE_URL?.trim() || "/blob.riv";
const riveArtboard = import.meta.env.VITE_BLOB_RIVE_ARTBOARD?.trim() || "Blob";
const riveStateMachine =
  import.meta.env.VITE_BLOB_RIVE_STATE_MACHINE?.trim() || "BlobFace";
const shouldRenderRive = faceRenderer !== "none" && riveSource.length > 0;

type BlobFaceState =
  | "sleeping"
  | "waking"
  | "knocked_out"
  | "idle"
  | "listening"
  | "thinking"
  | "speaking"
  | "focused"
  | "working"
  | "waiting_for_approval"
  | "happy"
  | "confused"
  | "concerned"
  | "done"
  | "error";

type BlobFaceVisuals = {
  energy?: number;
  faceIntensity?: number;
  faceVariant?: string;
  prop?: number;
};

type FaceStateDefaults = {
  blinkOnEnter?: boolean;
  energy: number;
  moodIntensity: number;
  prop: number;
  quirkOnEnter?: boolean;
};

const FACE_STATE_VALUES: Record<BlobFaceState, number> = {
  sleeping: 0,
  waking: 1,
  knocked_out: 2,
  idle: 3,
  listening: 4,
  thinking: 5,
  speaking: 6,
  focused: 7,
  working: 8,
  waiting_for_approval: 9,
  happy: 10,
  confused: 11,
  concerned: 12,
  done: 13,
  error: 14
};

const FACE_STATE_DEFAULTS: Record<BlobFaceState, FaceStateDefaults> = {
  sleeping: { energy: 0.02, moodIntensity: 0.4, prop: 6 },
  waking: { blinkOnEnter: true, energy: 0.2, moodIntensity: 0.65, prop: 0 },
  knocked_out: { energy: 0, moodIntensity: 0.8, prop: 7 },
  idle: { blinkOnEnter: true, energy: 0.35, moodIntensity: 0.35, prop: 0 },
  listening: { energy: 0.55, moodIntensity: 0.55, prop: 0 },
  thinking: {
    blinkOnEnter: true,
    energy: 0.5,
    moodIntensity: 0.7,
    prop: 3,
    quirkOnEnter: true
  },
  speaking: { energy: 0.5, moodIntensity: 0.45, prop: 0 },
  focused: { energy: 0.62, moodIntensity: 0.85, prop: 1 },
  working: { energy: 0.75, moodIntensity: 0.75, prop: 1, quirkOnEnter: true },
  waiting_for_approval: { energy: 0.5, moodIntensity: 0.75, prop: 5 },
  happy: { energy: 0.9, moodIntensity: 0.8, prop: 4, quirkOnEnter: true },
  confused: {
    blinkOnEnter: true,
    energy: 0.42,
    moodIntensity: 0.75,
    prop: 0,
    quirkOnEnter: true
  },
  concerned: { energy: 0.25, moodIntensity: 0.7, prop: 0 },
  done: { energy: 0.55, moodIntensity: 0.6, prop: 4, quirkOnEnter: true },
  error: { energy: 0.05, moodIntensity: 0.9, prop: 7, quirkOnEnter: true }
};

const FACE_STATES = new Set<BlobFaceState>([
  "sleeping",
  "waking",
  "knocked_out",
  "idle",
  "listening",
  "thinking",
  "speaking",
  "focused",
  "working",
  "waiting_for_approval",
  "happy",
  "confused",
  "concerned",
  "done",
  "error"
]);

type RiveRuntime = {
  stateMachineInputs: (name: string) => Array<{
    fire: () => void;
    name: string;
    value: boolean | number;
  }>;
};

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
  const [faceState, setFaceState] = useState<BlobFaceState>("listening");
  const [faceVisuals, setFaceVisuals] = useState<BlobFaceVisuals>({});
  const [riveFailed, setRiveFailed] = useState(false);
  const [apiReady, setApiReady] = useState<boolean | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const previousFaceStateRef = useRef<BlobFaceState | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const riveLayout = useMemo(
    () => new Layout({ fit: Fit.Contain, alignment: Alignment.Center }),
    []
  );
  const riveParams = useMemo(
    () =>
      shouldRenderRive
        ? {
            artboard: riveArtboard,
            autoplay: true,
            layout: riveLayout,
            onLoad: () => setRiveFailed(false),
            onLoadError: () => setRiveFailed(true),
            src: riveSource,
            stateMachines: riveStateMachine
          }
        : null,
    [riveLayout]
  );

  const { RiveComponent, rive } = useRive(riveParams);

  const applyFaceState = useCallback(
    (nextFaceState: BlobFaceState, nextVisuals: BlobFaceVisuals = {}) => {
      setFaceState(nextFaceState);
      setFaceVisuals(nextVisuals);
    },
    []
  );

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

  useEffect(() => {
    const defaults = FACE_STATE_DEFAULTS[faceState];
    const energy = clamp(faceVisuals.energy ?? defaults.energy);
    const moodIntensity = clamp(faceVisuals.faceIntensity ?? defaults.moodIntensity);
    const prop = Math.round(clamp(faceVisuals.prop ?? defaults.prop, 0, 7));
    const voiceLevel = faceState === "speaking" ? 0.5 : 0;

    setRiveInput(rive, riveStateMachine, "face_state", FACE_STATE_VALUES[faceState]);
    setRiveInput(rive, riveStateMachine, "is_speaking", faceState === "speaking");
    setRiveInput(rive, riveStateMachine, "voice_level", voiceLevel);
    setRiveInput(rive, riveStateMachine, "energy", energy);
    setRiveInput(rive, riveStateMachine, "prop", prop);
    setRiveInput(rive, riveStateMachine, "mood_intensity", moodIntensity);
  }, [faceState, faceVisuals, rive]);

  useEffect(() => {
    const defaults = FACE_STATE_DEFAULTS[faceState];
    const previousFaceState = previousFaceStateRef.current;
    previousFaceStateRef.current = faceState;

    if (previousFaceState === null || previousFaceState === faceState) {
      return;
    }

    if (defaults.blinkOnEnter) {
      fireRiveInput(rive, riveStateMachine, "blink");
    }

    if (defaults.quirkOnEnter) {
      fireRiveInput(rive, riveStateMachine, "quirk");
    }
  }, [faceState, rive]);

  const sendText = useCallback(
    async (text: string) => {
      if (!text.trim()) return;
      addMessage("user", text);
      applyFaceState("thinking");
      setCaption("thinking");
      try {
        const response = await window.blobDesktop.postJson<BlobApiResponse>(
          "/v1/message",
          { text }
        );
        addMessage("blob", response.speech || response.error || "…");
        setCaption(response.caption || "listening");
        applyFaceStateFromResponse(response, applyFaceState);
      } catch (err) {
        addMessage("blob", "I couldn't reach the server.");
        setCaption("offline");
        applyFaceState("error");
      }
    },
    [addMessage, applyFaceState]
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
      applyFaceState("listening");
      setCaption("listening…");
    } catch {
      addMessage("blob", "Microphone access denied. Check your browser permissions.");
    }
  }, [addMessage, applyFaceState, recordingState]);

  const stopRecording = useCallback(async () => {
    if (recordingState !== "recording") return;
    const recorder = mediaRecorderRef.current;
    if (!recorder) return;

    setRecordingState("processing");
    applyFaceState("thinking");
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
      applyFaceStateFromResponse(response, applyFaceState);
    } catch (err) {
      addMessage("blob", "Audio processing failed. Make sure the server has OPENAI_API_KEY set.");
      setCaption("error");
      applyFaceState("error");
    }
    setRecordingState("idle");
  }, [addMessage, applyFaceState, recordingState]);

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
      <section className="blob-orb" aria-label={`Blob is ${faceState}`}>
        <div className="rive-stage" aria-hidden="true">
          {shouldRenderRive && !riveFailed ? <RiveComponent /> : null}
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

function applyFaceStateFromResponse(
  response: BlobApiResponse,
  applyFaceState: (state: BlobFaceState, visuals?: BlobFaceVisuals) => void
) {
  applyFaceState(
    toBlobFaceState(response.face_state) ?? "listening",
    faceVisualsFromResponse(response)
  );
}

function toBlobFaceState(value: unknown): BlobFaceState | null {
  if (typeof value !== "string") {
    return null;
  }

  return FACE_STATES.has(value as BlobFaceState) ? (value as BlobFaceState) : null;
}

function faceVisualsFromResponse(response: BlobApiResponse): BlobFaceVisuals {
  const visuals: BlobFaceVisuals = {};

  if (response.energy !== undefined) {
    visuals.energy = clamp(response.energy);
  }

  if (response.prop !== undefined) {
    visuals.prop = Math.round(clamp(response.prop, 0, 7));
  }

  if (response.face_intensity !== undefined) {
    visuals.faceIntensity = clamp(response.face_intensity);
  }

  if (response.face_variant) {
    visuals.faceVariant = response.face_variant;
  }

  return visuals;
}

function setRiveInput(
  rive: RiveRuntime | null,
  stateMachineName: string,
  name: string,
  value: boolean | number
) {
  const input = rive
    ?.stateMachineInputs(stateMachineName)
    .find((candidate) => candidate.name === name);

  if (!input) {
    return;
  }

  try {
    input.value = value;
  } catch {
    // Placeholder Rive files may not expose the full final contract yet.
  }
}

function fireRiveInput(
  rive: RiveRuntime | null,
  stateMachineName: string,
  name: string
) {
  const input = rive
    ?.stateMachineInputs(stateMachineName)
    .find((candidate) => candidate.name === name);

  if (!input) {
    return;
  }

  try {
    input.fire();
  } catch {
    // Placeholder Rive files may not expose the full final contract yet.
  }
}

function clamp(value: number, min = 0, max = 1) {
  return Math.max(min, Math.min(max, value));
}
