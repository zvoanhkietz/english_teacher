import { describe, expect, it } from "vitest";
import { headsetInUse, isHeadsetLabel } from "../../src/audio/headset";

const device = (kind: MediaDeviceKind, deviceId: string, label: string): MediaDeviceInfo =>
  ({ kind, deviceId, label, groupId: "", toJSON: () => ({}) }) as MediaDeviceInfo;

describe("isHeadsetLabel", () => {
  it.each([
    "Bluetooth headset",
    "Headset earpiece",
    "AirPods Pro",
    "Galaxy Buds2 Pro",
    "External Headphones",
    "Wired headset",
    "Hands-Free AG Audio",
  ])("knows %s as a headset", (label) => {
    expect(isHeadsetLabel(label)).toBe(true);
  });

  it.each(["MacBook Pro Microphone", "Default", "Speakerphone", "", "Microphone (Realtek)"])(
    "does not take %s for one",
    (label) => {
      expect(isHeadsetLabel(label)).toBe(false);
    },
  );
});

describe("headsetInUse", () => {
  const none = async (): Promise<MediaDeviceInfo[]> => [];

  it("believes the microphone's own name first", async () => {
    expect(await headsetInUse("Bluetooth headset", none)).toBe(true);
  });

  it("then the computer's default output", async () => {
    const list = async () => [
      device("audioinput", "default", "Default - MacBook Pro Microphone"),
      device("audiooutput", "default", "Default - AirPods Pro"),
    ];
    expect(await headsetInUse("MacBook Pro Microphone", list)).toBe(true);
  });

  it("an output that is not the default one does not count", async () => {
    const list = async () => [
      device("audiooutput", "default", "Default - MacBook Pro Speakers"),
      device("audiooutput", "abc", "AirPods Pro"),
    ];
    expect(await headsetInUse("MacBook Pro Microphone", list)).toBe(false);
  });

  it("says no when the device list is refused", async () => {
    const refused = async (): Promise<MediaDeviceInfo[]> => {
      throw new Error("NotAllowed");
    };
    expect(await headsetInUse("", refused)).toBe(false);
  });
});
