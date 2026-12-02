/**
 * Webcam: local preview, small JPEG snapshots for the teacher, and a MediaPipe face observer
 * whose one-line result replaces most photos. Browser-only: covered by E2E.
 * Frames stay in memory; nothing is written to disk.
 */
import { FaceLandmarker, FilesetResolver } from "@mediapipe/tasks-vision";
import { CAMERA, SCENE } from "../config";
import { WorkMeter } from "../perf/load-meter";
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
  /** What looking for the face cost since the last call ("runs x average/worst ms"). */
  cost?(): string;
  /** What the camera offered and what was set ("zoom:1/1-8", "zoom:none"), for the journal. */
  readonly lens?: string;
}

/**
 * Looking for the face runs on the page's main thread. It may take at most this share of it:
 * after a look that took 100 ms the next one waits 900 ms, so a slow or hot phone looks less
 * often instead of holding up the lesson's sound.
 */
export const FACE_SHARE = 0.1;

/** A camera's zoom, as the browser describes it (many cameras have none). */
export interface ZoomRange {
  readonly min: number;
  readonly max: number;
}

/**
 * The zoom to set so that the camera shows as much as it can, or null when it already does
 * (or cannot zoom). A phone held close fills the picture with a face: zoomed out all the way,
 * the teacher sees a little more of the learner and the room.
 */
export function widestZoom(
  range: ZoomRange | undefined,
  current: number | undefined,
): number | null {
  if (!range || current === undefined) return null;
  return range.min < current ? range.min : null;
}

/** Zooms `track` out as far as it goes; says what the camera offered, for the journal. */
async function zoomOut(track: MediaStreamTrack | undefined): Promise<string> {
  if (!track?.getCapabilities) return "zoom:none";
  try {
    const range = (track.getCapabilities() as { zoom?: ZoomRange }).zoom;
    const current = (track.getSettings() as { zoom?: number }).zoom;
    if (!range || current === undefined) return "zoom:none";
    const target = widestZoom(range, current);
    if (target !== null) {
      await track.applyConstraints({ advanced: [{ zoom: target } as MediaTrackConstraintSet] });
    }
    return `zoom:${target ?? current}/${range.min}-${range.max}`;
  } catch {
    return "zoom:refused"; // the picture stays as the camera gives it
  }
}

/** When the next look may start, after one that started at `startedAt` and took `tookMs`. */
export function nextLookAt(startedAt: number, tookMs: number): number {
  return startedAt + tookMs / FACE_SHARE;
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
  const lens = await zoomOut(stream.getVideoTracks()[0]);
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
  let notBefore = 0;
  const cost = new WorkMeter();

  const observe = () => {
    const startedAt = performance.now();
    if (startedAt < notBefore) return; // the last look was slow: give the lesson its time
    if (!landmarker || video.readyState < 2 || video.currentTime === lastVideoTime) return;
    lastVideoTime = video.currentTime;
    const result = landmarker.detectForVideo(video, startedAt);
    const took = performance.now() - startedAt;
    cost.add(took);
    notBefore = nextLookAt(startedAt, took);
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
    cost: () => cost.take(),
    lens,
    stop() {
      window.clearInterval(timer);
      landmarker?.close();
      for (const track of stream.getTracks()) track.stop();
      video.srcObject = null;
    },
  };
}
