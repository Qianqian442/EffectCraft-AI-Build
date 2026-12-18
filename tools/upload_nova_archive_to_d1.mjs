#!/usr/bin/env node
import { createHash, randomUUID } from "node:crypto";
import { appendFile, readFile } from "node:fs/promises";
import { basename } from "node:path";

const workerUrl = (process.env.WORKER_URL || "").replace(/\/+$/, "");
const token = process.env.TEMP_ARCHIVE_TOKEN || "";
const archivePath = process.env.NOVA_ARCHIVE_PATH || "";
const chunkBytes = 96000;

if (!workerUrl || !token || !archivePath) {
  throw new Error("WORKER_URL, TEMP_ARCHIVE_TOKEN and NOVA_ARCHIVE_PATH are required.");
}

const bytes = await readFile(archivePath);
if (!bytes.length || bytes.length > 20 * 1024 * 1024) {
  throw new Error("Archive size is outside the supported 1..20 MiB range: " + bytes.length);
}
const sha256 = createHash("sha256").update(bytes).digest("hex");
const totalChunks = Math.ceil(bytes.length / chunkBytes);
const uploadId = "nova-" + randomUUID().replaceAll("-", "");
const headers = {
  "content-type": "application/json",
  "x-archive-token": token,
};

async function requestJson(url, options, label) {
  console.log(label + " -> " + (options.method || "GET") + " " + url);
  const response = await fetch(url, options);
  const bodyText = await response.text();
  let body;
  try {
    body = bodyText ? JSON.parse(bodyText) : {};
  } catch {
    throw new Error(label + ": Worker returned non-JSON HTTP " + response.status + ": " + bodyText.slice(0, 300));
  }
  if (!response.ok || body.ok === false) {
    throw new Error(label + ": HTTP " + response.status + ": " + JSON.stringify(body));
  }
  return body;
}

async function retryChunk(index, payload) {
  let lastError;
  for (let attempt = 1; attempt <= 4; attempt++) {
    try {
      return await requestJson(
        workerUrl + "/internal/effect-archive/" + encodeURIComponent(uploadId) + "/chunks",
        {
          method: "PUT",
          headers,
          body: JSON.stringify({ chunk_index: index, data_base64: payload.toString("base64") }),
        },
        "upload chunk " + (index + 1) + "/" + totalChunks,
      );
    } catch (error) {
      lastError = error;
      if (attempt < 4) await new Promise(resolve => setTimeout(resolve, 500 * attempt));
    }
  }
  throw lastError;
}

let initialized = false;
try {
  await requestJson(workerUrl + "/internal/effect-archive/init", {
    method: "POST",
    headers,
    body: JSON.stringify({
      upload_id: uploadId,
      original_name: basename(archivePath),
      expected_size: bytes.length,
      expected_sha256: sha256,
      total_chunks: totalChunks,
    }),
  }, "initialize archive upload");
  initialized = true;

  for (let index = 0; index < totalChunks; index++) {
    const start = index * chunkBytes;
    const payload = bytes.subarray(start, Math.min(start + chunkBytes, bytes.length));
    await retryChunk(index, payload);
    if ((index + 1) % 10 === 0 || index + 1 === totalChunks) {
      console.log("Uploaded " + (index + 1) + "/" + totalChunks + " chunks");
    }
  }

  const status = await requestJson(
    workerUrl + "/internal/effect-archive/" + encodeURIComponent(uploadId) + "/status",
    { method: "GET", headers },
    "verify archive upload",
  );
  const received = status.received_chunks || [];
  const receivedBytes = received.reduce((sum, chunk) => sum + Number(chunk.bytes || 0), 0);
  const indexes = new Set(received.map(chunk => Number(chunk.index)));
  if (received.length !== totalChunks || receivedBytes !== bytes.length) {
    throw new Error("D1 verification mismatch: " + received.length + "/" + totalChunks +
      " chunks, " + receivedBytes + "/" + bytes.length + " bytes");
  }
  for (let index = 0; index < totalChunks; index++) {
    if (!indexes.has(index)) throw new Error("D1 verification missing chunk " + index);
  }

  const summary = [
    "### Nova archive temporary D1 transfer",
    "",
    "- Upload ID: " + uploadId,
    "- File: " + basename(archivePath),
    "- Size: " + bytes.length + " bytes",
    "- SHA-256: " + sha256,
    "- Chunks verified: " + received.length + "/" + totalChunks,
    "- Bytes verified: " + receivedBytes,
    "",
  ].join("\n");
  if (process.env.GITHUB_STEP_SUMMARY) await appendFile(process.env.GITHUB_STEP_SUMMARY, summary);
  if (process.env.GITHUB_OUTPUT) {
    await appendFile(process.env.GITHUB_OUTPUT, "upload_id=" + uploadId + "\narchive_sha256=" + sha256 + "\n");
  }
  console.log("D1 archive upload verified: " + uploadId + " (" + bytes.length + " bytes, " +
    totalChunks + " chunks, SHA-256 " + sha256 + ")");
} catch (error) {
  if (initialized) {
    try {
      await requestJson(
        workerUrl + "/internal/effect-archive/" + encodeURIComponent(uploadId),
        { method: "DELETE", headers },
        "delete incomplete archive upload",
      );
    } catch (cleanupError) {
      console.error("Cleanup warning: " + cleanupError.message);
    }
  }
  throw error;
}
