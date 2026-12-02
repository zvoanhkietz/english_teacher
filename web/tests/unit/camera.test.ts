import { describe, expect, it, vi } from "vitest";
import {
  type CameraHandle,
  FACE_SHARE,
  nextLookAt,
  type Observation,
  widestZoom,
} from "../../src/camera/camera";
import {
  isLookingAtScreen,
  meanAbsDiff,
  SceneTracker,
  StableValue,
  toGray,
} from "../../src/camera/scene";
import { VisionLink } from "../../src/camera/vision-link";
import { decodeBinary } from "../../src/protocol";

const flat = (v: number, n = 768) => new Float32Array(n).fill(v);

describe("scene detection", () => {
  it("converts RGBA to luminance", () => {
    const gray = toGray(new Uint8ClampedArray([255, 255, 255, 255, 0, 0, 0, 255]));
    expect(gray[0]).toBeCloseTo(1);
    expect(gray[1]).toBe(0);
  });

  it("measures differences", () => {
    expect(meanAbsDiff(flat(0.2), flat(0.5))).toBeCloseTo(0.3);
    expect(meanAbsDiff(flat(0), flat(0, 3))).toBe(1); // size mismatch counts as changed
  });

  it("flags a change only against the last reference view", () => {
    const t = new SceneTracker();
    expect(t.update(flat(0.5))).toBe(false); // first view becomes the reference
    expect(t.update(flat(0.55))).toBe(false); // lighting flicker
    expect(t.update(flat(0.9))).toBe(true); // learner holds something up
    expect(t.update(flat(0.92))).toBe(false); // same new scene
  });

  it("estimates whether the head faces the screen", () => {
    const eyes = { leftEyeX: 0.4, leftEyeY: 0.4, rightEyeX: 0.6, rightEyeY: 0.4 };
    expect(isLookingAtScreen({ ...eyes, noseX: 0.5, noseY: 0.5 })).toBe(true);
    expect(isLookingAtScreen({ ...eyes, noseX: 0.6, noseY: 0.5 })).toBe(false); // turned away
    expect(isLookingAtScreen({ ...eyes, noseX: 0.5, noseY: 0.4 })).toBe(false); // looking down
    expect(
      isLookingAtScreen({
        noseX: 0.5,
        noseY: 0.5,
        leftEyeX: 0.5,
        leftEyeY: 0.4,
        rightEyeX: 0.5,
        rightEyeY: 0.4,
      }),
    ).toBe(false);
  });

  it("debounces observations", () => {
    const s = new StableValue<boolean>(3);
    const same = (a: boolean, b: boolean) => a === b;
    expect(s.push(true, same)).toBeUndefined();
    expect(s.push(true, same)).toBeUndefined();
    expect(s.push(true, same)).toBe(true);
    expect(s.push(true, same)).toBeUndefined(); // already reported
    s.push(false, same);
    s.push(true, same); // blip resets the run
    s.push(false, same);
    s.push(false, same);
    expect(s.push(false, same)).toBe(false);
  });
});

function fakeCamera() {
  let listener: (o: Observation) => void = () => undefined;
  const camera: CameraHandle = {
    capture: vi.fn(async () => ({
      jpeg: new Uint8Array([0xff, 0xd8, 0xff]).buffer,
      width: 448,
      height: 336,
      sceneChanged: true,
    })),
    onObservation: (cb) => {
      listener = cb;
    },
    stop: vi.fn(),
  };
  return { camera, observe: (o: Observation) => listener(o) };
}

describe("VisionLink", () => {
  it("starts once, forwards observations and frames, and stops", async () => {
    const { camera, observe } = fakeCamera();
    const sent = { json: vi.fn(), binary: vi.fn() };
    const video = document.createElement("video");
    video.hidden = true;
    const start = vi.fn(async () => camera);
    const link = new VisionLink(sent, start, video);
    expect(await Promise.all([link.enable(), link.enable()])).toEqual([true, true]);
    expect(start).toHaveBeenCalledOnce();
    expect(video.hidden).toBe(false);

    observe({ facePresent: true, lookingAtScreen: false });
    expect(sent.json).toHaveBeenCalledWith({
      type: "vision.observation",
      facePresent: true,
      lookingAtScreen: false,
    });
    await link.sendFrame();
    const frame = sent.binary.mock.calls[0]?.[0] as ArrayBuffer;
    expect(decodeBinary(frame).header).toEqual({
      type: "vision.frame",
      width: 448,
      height: 336,
      sceneChanged: true,
    });
    link.disable();
    expect(camera.stop).toHaveBeenCalled();
    expect(link.active).toBe(false);
    expect(sent.json).toHaveBeenLastCalledWith({ type: "vision.off" }); // server drops the photo
    await link.sendFrame();
    expect(sent.binary).toHaveBeenCalledOnce();
  });

  it("reports a denied camera", async () => {
    const link = new VisionLink(
      { json: vi.fn(), binary: vi.fn() },
      async () => {
        throw new Error("NotAllowedError");
      },
      document.createElement("video"),
    );
    expect(await link.enable()).toBe(false);
    expect(link.active).toBe(false);
  });
});

describe("the face tracker's share of the main thread", () => {
  it("waits nine times as long as a look took before the next one", () => {
    expect(FACE_SHARE).toBe(0.1);
    expect(nextLookAt(1000, 100)).toBe(2000); // 100 ms of work, then 900 ms for the lesson
  });

  it("looks at its usual pace when a look is quick", () => {
    expect(nextLookAt(1000, 5)).toBe(1050); // before the next 125 ms tick: nothing is skipped
  });
});

describe("the selfie camera's zoom", () => {
  it("is set as wide as the camera goes when it started closer", () => {
    expect(widestZoom({ min: 0.6, max: 8 }, 1)).toBe(0.6);
  });

  it("is left alone when it is already at its widest, or the camera has no zoom", () => {
    expect(widestZoom({ min: 1, max: 8 }, 1)).toBeNull();
    expect(widestZoom(undefined, 1)).toBeNull();
    expect(widestZoom({ min: 1, max: 4 }, undefined)).toBeNull();
  });
});
