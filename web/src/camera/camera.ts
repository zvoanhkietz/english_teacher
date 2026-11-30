/**
 * Webcam: local preview, small JPEG snapshots for the teacher, and a MediaPipe face observer
 * whose one-line result replaces most photos. Browser-only: covered by E2E.
 * Frames stay in memory; nothing is written to disk.
 */
import { FaceLandmarker, FilesetResolver } from "@mediapipe/tasks-vision";
import { CAMERA, SCENE } from "../config";
import type { VisionFrame } from "../protocol";
import { isLookingAtScreen, SceneTracker, StableValue, toGray } from "./scene";

export interface Observation {
  readonly facePresent: boolean;
  readonly lookingAtScreen: boolean;
}

export interface CameraHandle {
  capture(): Promise<VisionFrame | null>;
  onObservation(cb: (o: Observation) => void): void;
  stop(): void;
}

// MediaPipe face mesh landmark indices
const NOSE_TIP = 1;
const LEFT_EYE_OUTER = 33;
const RIGHT_EYE_OUTER = 263;

async function createLandmarker(): Promise<FaceLandmarker | null> {
  try {
    const fileset = await FilesetResolver.forVisionTasks(CAMERA.mediapipeWasm);
    return await FaceLandmarker.createFromOptions(fileset, {
      baseOptions: { modelAssetPath: CAMERA.faceModel, delegate: "GPU" },
      runningMode: "VIDEO",
      numFaces: 1,
    });
  } catch {
    return null; // camera still works for photos; only the text observation is missing
  }
}

export async function startCamera(video: HTMLVideoElement): Promise<CameraHandle> {
  const stream = await navigator.mediaDevices.getUserMedia({
    video: { width: CAMERA.width, height: CAMERA.height, facingMode: "user" },
    audio: false,
  });
  video.srcObject = stream;
  video.muted = true;
  await video.play();

  const snap = document.createElement("canvas");
  snap.width = CAMERA.snapWidth;
  snap.height = CAMERA.snapHeight;
  const thumb = document.createElement("canvas");
  thumb.width = SCENE.thumbWidth;
  thumb.height = SCENE.thumbHeight;
  const scene = new SceneTracker();
  const landmarker = await createLandmarker();
  const stable = new StableValue<Observation>(SCENE.stableSamples);
  let listener: (o: Observation) => void = () => undefined;
  let lastVideoTime = -1;

  const observe = () => {
    if (!landmarker || video.readyState < 2 || video.currentTime === lastVideoTime) return;
    lastVideoTime = video.currentTime;
    const result = landmarker.detectForVideo(video, performance.now());
    const face = result.faceLandmarks[0];
    const nose = face?.[NOSE_TIP];
    const left = face?.[LEFT_EYE_OUTER];
    const right = face?.[RIGHT_EYE_OUTER];
    const obs: Observation =
      nose && left && right
        ? {
            facePresent: true,
            lookingAtScreen: isLookingAtScreen({
              noseX: nose.x,
              noseY: nose.y,
              leftEyeX: left.x,
              leftEyeY: left.y,
              rightEyeX: right.x,
              rightEyeY: right.y,
            }),
          }
        : { facePresent: false, lookingAtScreen: false };
    const changed = stable.push(
      obs,
      (a, b) => a.facePresent === b.facePresent && a.lookingAtScreen === b.lookingAtScreen,
    );
    if (changed) listener(changed);
  };
  const timer = window.setInterval(observe, 1000 / CAMERA.observeFps);

  return {
    async capture() {
      if (video.readyState < 2) return null;
      const ctx = snap.getContext("2d");
      const tctx = thumb.getContext("2d", { willReadFrequently: true });
      if (!ctx || !tctx) return null;
      ctx.drawImage(video, 0, 0, snap.width, snap.height); // not mirrored: what the camera sees
      tctx.drawImage(video, 0, 0, thumb.width, thumb.height);
      const sceneChanged = scene.update(
        toGray(tctx.getImageData(0, 0, thumb.width, thumb.height).data),
      );
      const blob = await new Promise<Blob | null>((resolve) =>
        snap.toBlob(resolve, "image/jpeg", CAMERA.jpegQuality),
      );
      if (!blob) return null;
      return {
        jpeg: await blob.arrayBuffer(),
        width: snap.width,
        height: snap.height,
        sceneChanged,
      };
    },
    onObservation(cb) {
      listener = cb;
    },
    stop() {
      window.clearInterval(timer);
      landmarker?.close();
      for (const track of stream.getTracks()) track.stop();
      video.srcObject = null;
    },
  };
}
