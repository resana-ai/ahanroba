import { type Schemas, sendJson } from "@/lib/api/client";

type Instruction = Schemas["UploadInstruction"];

function put(
  url: string,
  body: Blob,
  onProgress: (loaded: number) => void,
  signal: AbortSignal,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    xhr.upload.onprogress = (event) => onProgress(event.loaded);
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300
        ? resolve()
        : reject(new Error(`upload failed with ${xhr.status}`));
    xhr.onerror = () => reject(new Error("network error"));
    xhr.onabort = () => reject(new DOMException("aborted", "AbortError"));
    signal.addEventListener("abort", () => xhr.abort(), { once: true });
    xhr.send(body);
  });
}

export async function uploadFile(
  batchId: string,
  instruction: Instruction,
  file: File,
  onProgress: (fraction: number) => void,
  signal: AbortSignal,
): Promise<void> {
  if (instruction.method === "done") {
    onProgress(1);
    return;
  }
  if (instruction.method === "put" && instruction.url) {
    await put(instruction.url, file, (loaded) => onProgress(loaded / file.size), signal);
  } else {
    const size = instruction.part_size;
    const finished = new Set(instruction.uploaded_parts);
    let base = [...finished].reduce(
      (sum, n) => sum + Math.min(size, file.size - (n - 1) * size),
      0,
    );
    for (const [index, url] of instruction.part_urls.entries()) {
      const number = index + 1;
      if (finished.has(number)) continue;
      const chunk = file.slice(index * size, Math.min(file.size, number * size));
      await put(url, chunk, (loaded) => onProgress((base + loaded) / file.size), signal);
      base += chunk.size;
    }
  }
  await sendJson("POST", `/v1/imports/${batchId}/files/${instruction.file_id}/complete`, {
    parts: [],
  });
  onProgress(1);
}
