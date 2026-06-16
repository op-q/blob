"use client";

import { useEffect } from "react";
import { Fit, Layout, useRive, useStateMachineInput } from "@rive-app/react-canvas";

const RIVE_URL = process.env.NEXT_PUBLIC_BLOB_RIVE_URL?.trim();
const RIVE_ARTBOARD = process.env.NEXT_PUBLIC_BLOB_RIVE_ARTBOARD?.trim() || "Blob";
const RIVE_STATE_MACHINE =
  process.env.NEXT_PUBLIC_BLOB_RIVE_STATE_MACHINE?.trim() || "BlobFace";

export function BlobFace() {
  if (!RIVE_URL) {
    return <div aria-hidden="true" className="blob-face blob-face--blank" />;
  }

  return <RiveBlobFace source={RIVE_URL} />;
}

function RiveBlobFace({ source }: { source: string }) {
  const { RiveComponent, rive } = useRive({
    artboard: RIVE_ARTBOARD,
    autoplay: true,
    layout: new Layout({ fit: Fit.Contain }),
    src: source,
    stateMachines: RIVE_STATE_MACHINE
  });
  const faceState = useStateMachineInput(rive, RIVE_STATE_MACHINE, "face_state");
  const isSpeaking = useStateMachineInput(rive, RIVE_STATE_MACHINE, "is_speaking");
  const voiceLevel = useStateMachineInput(rive, RIVE_STATE_MACHINE, "voice_level");
  const moodIntensity = useStateMachineInput(rive, RIVE_STATE_MACHINE, "mood_intensity");

  useEffect(() => {
    if (faceState) faceState.value = 3;
    if (isSpeaking) isSpeaking.value = false;
    if (voiceLevel) voiceLevel.value = 0;
    if (moodIntensity) moodIntensity.value = 0.35;
  }, [faceState, isSpeaking, moodIntensity, voiceLevel]);

  return (
    <div aria-label="Blob idle face" className="blob-face">
      <RiveComponent />
    </div>
  );
}
