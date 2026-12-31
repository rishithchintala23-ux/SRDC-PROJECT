export const MAX_FILE_BYTES = 32 * 1024 ** 2;
export async function hashFile(file, subtle = globalThis.crypto.subtle) {
  if (!file || !Number.isSafeInteger(file.size) || file.size < 0 || file.size > MAX_FILE_BYTES) {
    throw new Error("Choose a file of 32 MiB or less.");
  }
  const bytes = await file.arrayBuffer();
  if (bytes.byteLength !== file.size) throw new Error("File could not be read completely.");
  const digest = await subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
}

export async function copyDigest(value, clipboard = globalThis.navigator?.clipboard) {
  if (typeof value !== "string" || !/^[a-f0-9]{64}$/.test(value) || value.length !== 64) {
    throw new Error("No local digest to copy.");
  }
  if (!clipboard?.writeText) throw new Error("Clipboard unavailable.");
  await clipboard.writeText(value);
}
