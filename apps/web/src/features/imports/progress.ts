export function stageFraction(
  status: string,
  progress: Record<string, unknown> | null | undefined,
): number | null {
  const p = progress ?? {};
  const ratio = (done: unknown, total: unknown) => {
    const d = Number(done);
    const t = Number(total);
    return Number.isFinite(d) && Number.isFinite(t) && t > 0 ? Math.min(1, d / t) : null;
  };
  if (status === "processing") return ratio(p.items_done, p.items_total) ?? 0;
  if (status === "committing") return ratio(p.chunks_done, p.chunks_total) ?? 0;
  if (status === "uploading") return ratio(p.files_uploaded, p.files_total);
  return null;
}
