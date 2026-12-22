import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const frontendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const manifest = JSON.parse(
  await readFile(path.join(frontendDir, "scripts", "asset-manifest.json"), "utf8"),
);

let downloaded = 0;
for (const asset of manifest) {
  const destination = path.join(frontendDir, asset.path);
  await mkdir(path.dirname(destination), { recursive: true });
  const response = await fetch(asset.url, {
    headers: { "User-Agent": "PickForge asset fetcher" },
  });
  if (!response.ok) {
    throw new Error(`Failed to download ${asset.url}: ${response.status}`);
  }
  const bytes = Buffer.from(await response.arrayBuffer());
  if (!bytes.subarray(0, 4).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47]))) {
    throw new Error(`Downloaded asset is not a PNG: ${asset.url}`);
  }
  await writeFile(destination, bytes);
  downloaded += 1;
}
console.log(`Fetched ${downloaded} PickForge portrait/map assets.`);
