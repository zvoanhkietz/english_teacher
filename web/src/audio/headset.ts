/**
 * Is the learner wearing headphones? A learner with a headset on still had to tick "Tai nghe"
 * by hand (2026-12-03), and without it Emma listens as if her voice came from a loudspeaker:
 * only loud, clear speech can interrupt her.
 *
 * Browsers do not say where sound goes, only what the devices are called: the microphone in use
 * (a Bluetooth or wired headset brings its own) and, on a computer, the default output ("Default -
 * AirPods Pro", "Default - External Headphones"). Earphones without a microphone on a phone, and
 * iPhones, which name no device, cannot be told apart: there the learner still ticks it.
 */

const HEADSET = /bluetooth|headset|headphone|earphone|earbud|airpods|\bbuds|hands-?free|tai nghe/i;

export function isHeadsetLabel(label: string): boolean {
  return HEADSET.test(label);
}

/** The output the system plays to by default (a computer lists it; a phone usually does not). */
function defaultOutput(devices: readonly MediaDeviceInfo[]): MediaDeviceInfo | undefined {
  return devices.find((d) => d.kind === "audiooutput" && d.deviceId === "default");
}

/** Is a headset in use, judged from the microphone's name and the default output's name. */
export async function headsetInUse(
  micLabel: string,
  listDevices: () => Promise<MediaDeviceInfo[]>,
): Promise<boolean> {
  if (isHeadsetLabel(micLabel)) return true;
  try {
    const output = defaultOutput(await listDevices());
    return output !== undefined && isHeadsetLabel(output.label);
  } catch {
    return false; // the list is refused: say nothing rather than guess
  }
}
