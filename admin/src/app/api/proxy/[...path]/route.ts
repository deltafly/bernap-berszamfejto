/**
 * Proxy minden /api/proxy/<path>-t a backend felé, a cookie-ból kiolvasott
 * JWT-t Bearer-Authorization-be teszi. A frontend így nem látja a tokent.
 *
 * Minden HTTP-metódus külön, nevesített route-handler-ként van exportálva.
 * (A korábbi `export { handle as GET, handle as POST }` alias-minta a Next 15
 * route-loaderében nem-determinisztikusan 404/405-öt okozhatott a nem-GET
 * metódusoknál — innen jött a cég-létrehozás POST 404.)
 */
import { NextRequest, NextResponse } from 'next/server';
import { getToken } from '@/lib/auth';

export const dynamic = 'force-dynamic';

const BACKEND_URL = process.env.BACKEND_URL ?? 'http://localhost:8000';

async function handle(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const target = `${BACKEND_URL}/${path.join('/')}${req.nextUrl.search}`;

  const token = await getToken();
  const headers = new Headers();
  for (const [k, v] of req.headers.entries()) {
    if (['host', 'cookie', 'connection', 'content-length'].includes(k.toLowerCase())) continue;
    headers.set(k, v);
  }
  if (token) headers.set('Authorization', `Bearer ${token}`);

  const init: RequestInit = {
    method: req.method,
    headers,
  };
  if (!['GET', 'HEAD'].includes(req.method)) {
    init.body = await req.text();
  }

  const upstream = await fetch(target, init);
  const buf = await upstream.arrayBuffer();
  const outHeaders: Record<string, string> = {
    'Content-Type': upstream.headers.get('Content-Type') ?? 'application/json',
  };
  // Bináris letöltések (PDF/ZIP/CSV/XLSX) fájlnevét + cache-tiltását továbbítjuk,
  // különben a böngésző fájlnév nélkül, esetleg inline próbálná megnyitni.
  const disposition = upstream.headers.get('Content-Disposition');
  if (disposition) outHeaders['Content-Disposition'] = disposition;
  const cacheControl = upstream.headers.get('Cache-Control');
  if (cacheControl) outHeaders['Cache-Control'] = cacheControl;
  return new NextResponse(buf, {
    status: upstream.status,
    headers: outHeaders,
  });
}

export async function GET(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  return handle(req, ctx);
}
export async function POST(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  return handle(req, ctx);
}
export async function PUT(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  return handle(req, ctx);
}
export async function PATCH(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  return handle(req, ctx);
}
export async function DELETE(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  return handle(req, ctx);
}
