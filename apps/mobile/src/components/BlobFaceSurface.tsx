import { StyleSheet, View } from "react-native";

import { BlobFace } from "./BlobFace";
import type { BlobFaceState } from "../types/blob";

type BlobFaceSurfaceProps = {
  activity?: number;
  state: BlobFaceState;
};

const FACE_RENDERER = process.env.EXPO_PUBLIC_BLOB_FACE_RENDERER?.trim().toLowerCase();
const RIVE_URL = process.env.EXPO_PUBLIC_BLOB_RIVE_URL?.trim();
const RIVE_ARTBOARD = process.env.EXPO_PUBLIC_BLOB_RIVE_ARTBOARD?.trim() || "Blob";
const RIVE_STATE_MACHINE =
  process.env.EXPO_PUBLIC_BLOB_RIVE_STATE_MACHINE?.trim() || "BlobFace";
let riveFaceComponent: typeof import("./BlobRiveFace").BlobRiveFace | null | undefined;

export function BlobFaceSurface({ activity = 0, state }: BlobFaceSurfaceProps) {
  if (FACE_RENDERER === "none") {
    return <View style={styles.faceSpace} />;
  }

  if (FACE_RENDERER === "rive") {
    if (!RIVE_URL) {
      return <View style={styles.faceSpace} />;
    }

    const BlobRiveFace = getBlobRiveFace();
    if (!BlobRiveFace) {
      return <View style={styles.faceSpace} />;
    }

    return (
      <BlobRiveFace
        activity={activity}
        artboardName={RIVE_ARTBOARD}
        source={RIVE_URL}
        state={state}
        stateMachineName={RIVE_STATE_MACHINE}
      />
    );
  }

  return <BlobFace activity={activity} state={state} />;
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
  }
});
