import {
  DeleteObjectCommand,
  GetObjectCommand,
  PutObjectCommand,
  S3Client,
} from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";
import crypto from "node:crypto";

const SAFE_FOLDERS = new Set(["evidence", "recordings", "invoices", "exports"]);
const ALLOWED_MIME_PREFIXES = [
  "application/pdf",
  "image/png",
  "image/jpeg",
  "image/webp",
  "audio/wav",
  "audio/mpeg",
  "audio/webm",
  "text/plain",
  "text/csv",
];

let cachedS3Client: S3Client | null = null;

export function getNeonStorageBucket(): string {
  return process.env.NEON_STORAGE_BUCKET || "assets";
}

export function isNeonStorageConfigured(): boolean {
  return Boolean(
    process.env.AWS_ENDPOINT_URL_S3 &&
      process.env.AWS_ACCESS_KEY_ID &&
      process.env.AWS_SECRET_ACCESS_KEY &&
      process.env.AWS_REGION
  );
}

export function getNeonS3Client(): S3Client {
  if (!isNeonStorageConfigured()) {
    throw new Error("Neon Object Storage credentials are not configured.");
  }
  if (!cachedS3Client) {
    cachedS3Client = new S3Client({
      forcePathStyle: true,
      endpoint: process.env.AWS_ENDPOINT_URL_S3,
      region: process.env.AWS_REGION || "ap-southeast-1",
      credentials: {
        accessKeyId: process.env.AWS_ACCESS_KEY_ID!,
        secretAccessKey: process.env.AWS_SECRET_ACCESS_KEY!,
      },
    });
  }
  return cachedS3Client;
}

export function sanitizeStorageFileName(fileName: string): string {
  const base = fileName.split(/[\\/]/).pop() || "upload.bin";
  const cleaned = base.replace(/[^a-zA-Z0-9._-]/g, "_").replace(/^\.+/, "");
  return (cleaned || "upload.bin").slice(0, 120);
}

export function normalizeStorageFolder(folder?: string): string {
  const f = (folder || "evidence").trim().toLowerCase();
  return SAFE_FOLDERS.has(f) ? f : "evidence";
}

export function isAllowedContentType(contentType: string): boolean {
  const lower = contentType.split(";")[0].trim().toLowerCase();
  return ALLOWED_MIME_PREFIXES.includes(lower);
}

export function buildTenantObjectKey(orgId: string, folder: string, fileName: string): string {
  const safeOrg = orgId.replace(/[^a-zA-Z0-9_-]/g, "");
  if (!safeOrg) throw new Error("Invalid organization identifier.");
  const safeFolder = normalizeStorageFolder(folder);
  const safeName = sanitizeStorageFileName(fileName);
  return `orgs/${safeOrg}/${safeFolder}/${crypto.randomUUID()}-${safeName}`;
}

export function isKeyOwnedByOrg(objectKey: string, orgId: string): boolean {
  const safeOrg = orgId.replace(/[^a-zA-Z0-9_-]/g, "");
  return Boolean(safeOrg && objectKey.startsWith(`orgs/${safeOrg}/`) && !objectKey.includes(".."));
}

export async function createPresignedUploadUrl(
  objectKey: string,
  contentType: string,
  expiresIn = 900
): Promise<string> {
  const s3 = getNeonS3Client();
  const cmd = new PutObjectCommand({
    Bucket: getNeonStorageBucket(),
    Key: objectKey,
    ContentType: contentType,
  });
  return getSignedUrl(s3, cmd, { expiresIn });
}

export async function createPresignedDownloadUrl(
  objectKey: string,
  expiresIn = 3600
): Promise<string> {
  const s3 = getNeonS3Client();
  const cmd = new GetObjectCommand({
    Bucket: getNeonStorageBucket(),
    Key: objectKey,
  });
  return getSignedUrl(s3, cmd, { expiresIn });
}

export async function uploadObjectBuffer(
  objectKey: string,
  body: Buffer | Uint8Array | string,
  contentType: string
): Promise<void> {
  const s3 = getNeonS3Client();
  await s3.send(
    new PutObjectCommand({
      Bucket: getNeonStorageBucket(),
      Key: objectKey,
      Body: body,
      ContentType: contentType,
    })
  );
}

export async function deleteStorageObjectKey(objectKey: string): Promise<void> {
  const s3 = getNeonS3Client();
  await s3.send(
    new DeleteObjectCommand({
      Bucket: getNeonStorageBucket(),
      Key: objectKey,
    })
  );
}
