// Copy runtime assets that libraries load by URL into public/vendor (served as-is, never bundled),
// and download the avatar + face model once into public/ if missing.
import { cpSync, existsSync, mkdirSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const nm = join(root, "node_modules");
const pub = join(root, "public");
const out = join(pub, "vendor");

const LIVE2D_SAMPLES =
  "https://raw.githubusercontent.com/Live2D/CubismWebSamples/master/Samples/Resources";
const LIVE2D_MODELS = ["Mao", "Haru", "Hiyori"];
const DOWNLOADS = [
  // Live2D Cubism Core: "Redistributable Code" under Live2D's Proprietary Software License.
  {
    url: "https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js",
    to: join(pub, "vendor", "live2d", "live2dcubismcore.min.js"),
  },
  // Anime classroom from the same Live2D samples (default background).
  { url: `${LIVE2D_SAMPLES}/back_class_normal.png`, to: join(pub, "backgrounds", "classroom.png") },
  {
    url: "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
    to: join(pub, "models", "face_landmarker.task"),
  },
];

function copyMatching(fromDir, toDir, test) {
  if (!existsSync(fromDir)) throw new Error(`missing ${fromDir}; run pnpm install`);
  mkdirSync(toDir, { recursive: true });
  const files = readdirSync(fromDir).filter(test);
  for (const f of files) cpSync(join(fromDir, f), join(toDir, f));
  return files.length;
}

async function download({ url, to }) {
  if (existsSync(to)) return "cached";
  const res = await fetch(url);
  if (!res.ok) throw new Error(`download ${url}: HTTP ${res.status}`);
  mkdirSync(dirname(to), { recursive: true });
  writeFileSync(to, Buffer.from(await res.arrayBuffer()));
  return "downloaded";
}

rmSync(out, { recursive: true, force: true });
const counts = {
  vad: copyMatching(
    join(nm, "@ricky0123", "vad-web", "dist"),
    join(out, "vad"),
    (f) => f.endsWith(".onnx") || f === "vad.worklet.bundle.min.js",
  ),
  ort: copyMatching(join(nm, "onnxruntime-web", "dist"), join(out, "ort"), (f) =>
    /^ort-wasm.*\.(wasm|mjs)$/.test(f),
  ),
  mediapipe: copyMatching(
    join(nm, "@mediapipe", "tasks-vision", "wasm"),
    join(out, "mediapipe"),
    () => true,
  ),
};

/** Every file a Cubism model3.json references (moc, textures, physics, motions, ...). */
function live2dFiles(settings) {
  const refs = settings.FileReferences ?? {};
  const motions = Object.values(refs.Motions ?? {}).flat();
  return [
    refs.Moc,
    ...(refs.Textures ?? []),
    refs.Physics,
    refs.Pose,
    refs.DisplayInfo,
    refs.UserData,
    ...(refs.Expressions ?? []).map((e) => e.File),
    ...motions.flatMap((m) => [m.File, m.Sound]),
  ].filter(Boolean);
}

// Live2D official sample characters (Free Material License; personal/small-scale use).
async function downloadLive2D(name) {
  const dir = join(pub, "live2d", name);
  const settingsPath = join(dir, `${name}.model3.json`);
  if (existsSync(settingsPath)) return "cached";
  const res = await fetch(`${LIVE2D_SAMPLES}/${name}/${name}.model3.json`);
  if (!res.ok) throw new Error(`model3.json HTTP ${res.status}`);
  const text = await res.text();
  for (const file of live2dFiles(JSON.parse(text))) {
    await download({ url: `${LIVE2D_SAMPLES}/${name}/${file}`, to: join(dir, file) });
  }
  writeFileSync(settingsPath, text);
  return "downloaded";
}

for (const name of LIVE2D_MODELS) {
  try {
    console.log(`copy-vendor: live2d/${name} ${await downloadLive2D(name)}`);
  } catch (err) {
    console.warn(`copy-vendor: could not fetch Live2D ${name}: ${err}`);
  }
}

for (const d of DOWNLOADS) {
  try {
    console.log(`copy-vendor: ${d.to.replace(root, ".")} ${await download(d)}`);
  } catch (err) {
    console.warn(`copy-vendor: could not fetch ${d.url}: ${err}`);
  }
}
console.log(`copy-vendor: ${JSON.stringify(counts)} -> public/vendor`);
