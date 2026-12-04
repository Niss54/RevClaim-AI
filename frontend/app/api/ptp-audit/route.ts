import { NextRequest, NextResponse } from 'next/server';
import { generatePtpAuditNote } from '@/lib/ptp-audit';

export async function POST(req: NextRequest) {
  try {
    const body = await req.json();
    const note = generatePtpAuditNote(body);
    return NextResponse.json({ success: true, auditNote: note });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Audit note generation failed';
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
