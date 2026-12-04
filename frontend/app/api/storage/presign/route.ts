import { NextRequest, NextResponse } from "next/server";
import { verifyNeonAuthRequest } from "@/lib/neon-auth-server";
import {
  isNeonDatabaseConfigured,
  listStorageObjectsForOrg,
  queryNeon,
  recordStorageObjectMetadata,
  resolveUserOrgId,
} from "@/lib/neon-db";
import {
  buildTenantObjectKey,
  createPresignedDownloadUrl,
  createPresignedUploadUrl,
  deleteStorageObjectKey,
  getNeonStorageBucket,
  isAllowedContentType,
  isKeyOwnedByOrg,
  isNeonStorageConfigured,
} from "@/lib/neon-storage";

const MAX_FILE_BYTES = 25 * 1024 * 1024;

export async function GET(req: NextRequest) {
  const user = await verifyNeonAuthRequest(req);
  if (!user) {
    return NextResponse.json({ error: "Authentication required." }, { status: 401 });
  }
  if (!isNeonDatabaseConfigured()) {
    return NextResponse.json({ error: "Database is not configured." }, { status: 503 });
  }

  const orgId = await resolveUserOrgId(user);
  const key = req.nextUrl.searchParams.get("key")?.trim();

  if (key) {
    if (!isKeyOwnedByOrg(key, orgId)) {
      return NextResponse.json({ error: "Forbidden object key." }, { status: 403 });
    }
    if (!isNeonStorageConfigured()) {
      return NextResponse.json({ error: "Object storage is not configured." }, { status: 503 });
    }
    const downloadUrl = await createPresignedDownloadUrl(key, 900);
    return NextResponse.json({ bucket: getNeonStorageBucket(), objectKey: key, downloadUrl });
  }

  const objects = await listStorageObjectsForOrg(orgId);
  return NextResponse.json({
    bucket: getNeonStorageBucket(),
    storageConfigured: isNeonStorageConfigured(),
    objects,
  });
}

export async function POST(req: NextRequest) {
  const user = await verifyNeonAuthRequest(req);
  if (!user) {
    return NextResponse.json({ error: "Authentication required." }, { status: 401 });
  }
  if (!isNeonDatabaseConfigured()) {
    return NextResponse.json({ error: "Database is not configured." }, { status: 503 });
  }
  if (!isNeonStorageConfigured()) {
    return NextResponse.json({ error: "Neon Object Storage is not configured." }, { status: 503 });
  }

  const body = (await req.json().catch(() => null)) as {
    fileName?: string;
    contentType?: string;
    folder?: string;
    sizeBytes?: number;
    invoiceId?: string;
  } | null;

  if (!body?.fileName || !body?.contentType) {
    return NextResponse.json({ error: "fileName and contentType are required." }, { status: 400 });
  }
  if (!isAllowedContentType(body.contentType)) {
    return NextResponse.json({ error: "Unsupported file content type." }, { status: 415 });
  }
  const sizeBytes = Number(body.sizeBytes ?? 0);
  if (!Number.isFinite(sizeBytes) || sizeBytes < 0 || sizeBytes > MAX_FILE_BYTES) {
    return NextResponse.json({ error: "File size exceeds 25 MB limit." }, { status: 400 });
  }

  const orgId = await resolveUserOrgId(user);
  const objectKey = buildTenantObjectKey(orgId, body.folder || "evidence", body.fileName);

  try {
    const uploadUrl = await createPresignedUploadUrl(objectKey, body.contentType, 900);
    const metadata = await recordStorageObjectMetadata({
      orgId,
      invoiceId: body.invoiceId || null,
      bucketName: getNeonStorageBucket(),
      objectKey,
      fileName: body.fileName,
      contentType: body.contentType,
      sizeBytes,
      uploadedBy: user.userId,
    });
    return NextResponse.json(
      {
        bucket: getNeonStorageBucket(),
        objectKey,
        uploadUrl,
        metadata,
      },
      { status: 201 }
    );
  } catch (err) {
    const message = err instanceof Error ? err.message : "Failed to presign object upload.";
    return NextResponse.json({ error: message }, { status: 503 });
  }
}

export async function DELETE(req: NextRequest) {
  const user = await verifyNeonAuthRequest(req);
  if (!user) {
    return NextResponse.json({ error: "Authentication required." }, { status: 401 });
  }
  const body = (await req.json().catch(() => null)) as { objectKey?: string } | null;
  const objectKey = body?.objectKey?.trim() || "";
  if (!objectKey) {
    return NextResponse.json({ error: "objectKey is required." }, { status: 400 });
  }

  const orgId = await resolveUserOrgId(user);
  if (!isKeyOwnedByOrg(objectKey, orgId)) {
    return NextResponse.json({ error: "Forbidden object key." }, { status: 403 });
  }

  if (isNeonStorageConfigured()) {
    await deleteStorageObjectKey(objectKey).catch(() => {});
  }
  if (isNeonDatabaseConfigured()) {
    await queryNeon(
      `DELETE FROM public.storage_objects WHERE org_id = $1::uuid AND object_key = $2`,
      [orgId, objectKey]
    );
  }
  return NextResponse.json({ deleted: true, objectKey });
}
