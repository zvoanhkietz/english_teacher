/** Connects the webcam to the server: face observations as JSON, snapshots as binary frames. */
import { type ClientJson, visionFrame } from "../protocol";
import type { CameraHandle } from "./camera";

export interface VisionSender {
  json(msg: ClientJson): void;
  binary(frame: ArrayBuffer): void;
}

export class VisionLink {
  private camera: CameraHandle | null = null;
  private starting: Promise<boolean> | null = null;

  constructor(
    private readonly sender: VisionSender,
    private readonly startCamera: (video: HTMLVideoElement) => Promise<CameraHandle>,
    private readonly video: HTMLVideoElement,
  ) {}

  get active(): boolean {
    return this.camera !== null;
  }

  /** Starts the camera once; resolves false if the camera is unavailable or denied. */
  enable(): Promise<boolean> {
    if (this.camera) return Promise.resolve(true);
    this.starting ??= this.startCamera(this.video)
      .then((camera) => {
        this.camera = camera;
        this.video.hidden = false;
        camera.onObservation((o) =>
          this.sender.json({
            type: "vision.observation",
            facePresent: o.facePresent,
            lookingAtScreen: o.lookingAtScreen,
          }),
        );
        return true;
      })
      .catch(() => false)
      .finally(() => {
        this.starting = null;
      });
    return this.starting;
  }

  /** Sends the current view; the server decides whether the teacher actually gets it. */
  async sendFrame(): Promise<void> {
    const frame = await this.camera?.capture();
    if (frame) this.sender.binary(visionFrame(frame));
  }

  /** What looking for the face cost lately (null: no camera, or it does not say). */
  cost(): string | null {
    return this.camera?.cost?.() ?? null;
  }

  /** What the camera offered and what zoom was set (null: no camera, or it does not say). */
  lens(): string | null {
    return this.camera?.lens ?? null;
  }

  disable(): void {
    if (this.camera) this.sender.json({ type: "vision.off" }); // the server drops the last photo
    this.camera?.stop();
    this.camera = null;
    this.video.hidden = true;
  }
}
