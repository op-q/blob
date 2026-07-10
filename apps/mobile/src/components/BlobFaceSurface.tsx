import { Image, StyleSheet, View } from "react-native";

import type { BlobFaceState, BlobFaceVisuals } from "../types/blob";

type BlobFaceSurfaceProps = {
  activity?: number;
  state: BlobFaceState;
  visuals?: BlobFaceVisuals;
};

const FACE_RENDERER =
  process.env.EXPO_PUBLIC_BLOB_FACE_RENDERER?.trim().toLowerCase() || "rive";
const FACE_FALLBACK =
  process.env.EXPO_PUBLIC_BLOB_FACE_FALLBACK?.trim().toLowerCase() || "blank";
const RIVE_URL = process.env.EXPO_PUBLIC_BLOB_RIVE_URL?.trim();
const RIVE_ARTBOARD = process.env.EXPO_PUBLIC_BLOB_RIVE_ARTBOARD?.trim() || "Blob";
const RIVE_STATE_MACHINE =
  process.env.EXPO_PUBLIC_BLOB_RIVE_STATE_MACHINE?.trim() || "BlobFace";
// Product policy (docs/product/blob-face-language.md): the mascot fallback may
// only ever be one owner-approved static image — no animation, no face-state
// mapping, no per-state sprites. Until that asset is approved and checked in
// under assets/images/, this stays null and the fallback renders blank space
// even when EXPO_PUBLIC_BLOB_FACE_FALLBACK=mascot.
const MASCOT_ASSET: number | null = null;
let riveFaceComponent: typeof import("./BlobRiveFace").BlobRiveFace | null | undefined;

export function BlobFaceSurface({
  activity = 0,
  state,
  visuals = {}
}: BlobFaceSurfaceProps) {
  if (FACE_RENDERER === "none") {
    return <FaceFallback />;
  }

  if (!RIVE_URL) {
    return <FaceFallback />;
  }

  const BlobRiveFace = getBlobRiveFace();
  if (!BlobRiveFace) {
    return <FaceFallback />;
  }

  return (
    <BlobRiveFace
      activity={activity}
      artboardName={RIVE_ARTBOARD}
      blinkSignal={visuals.blinkSignal}
      energy={visuals.energy}
      moodIntensity={visuals.faceIntensity}
      prop={visuals.prop}
      quirkSignal={visuals.quirkSignal}
      source={RIVE_URL}
      state={state}
      stateMachineName={RIVE_STATE_MACHINE}
    />
  );
}

function FaceFallback() {
  if (FACE_FALLBACK === "mascot" && MASCOT_ASSET !== null) {
    return (
      <View style={styles.faceSpace}>
        <Image resizeMode="contain" source={MASCOT_ASSET} style={styles.mascot} />
      </View>
    );
  }

  return <View style={styles.faceSpace} />;
}

function getBlobRiveFace() {
  if (riveFaceComponent !== undefined) {
    return riveFaceComponent;
  }

  try {
    riveFaceComponent = (
      require("./BlobRiveFace") as typeof import("./BlobRiveFace")
    ).BlobRiveFace;
  } catch {
    riveFaceComponent = null;
  }

  return riveFaceComponent;
}

const styles = StyleSheet.create({
  faceSpace: {
    height: 224,
    width: 320
  },
  mascot: {
    height: "100%",
    width: "100%"
  }
});
