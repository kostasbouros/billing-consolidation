import { problemTitle } from "../admin/problem";
import { api } from "../api/client";

export type AxEntity = "41" | "49";
/** `message` null: the API could not be reached (the caller words it in the user's language). */
export type UploadOutcome = { ok: true; batchId: number } | { ok: false; message: string | null };

/** Sends one file as its own upload, so each CSV carries its own business line and one refused
 * file does not stop the others. The key makes a retry of the same file safe. */
export async function uploadOne(file: File, period: string, axEntity: AxEntity | null, key: string, distributorId: number | null = null): Promise<UploadOutcome> {
  try {
    const { data, error } = await api.POST("/api/v1/imports", {
      // The schema types files as strings (binary); the browser sends the File itself.
      body: { files: [file as unknown as string], period, ax_entity: axEntity, distributor_id: distributorId },
      params: { header: { "Idempotency-Key": key } },
      bodySerializer: (body) => {
        const form = new FormData();
        for (const f of body.files) form.append("files", f as unknown as Blob);
        form.append("period", body.period);
        if (body.ax_entity) form.append("ax_entity", body.ax_entity);
        if (body.distributor_id) form.append("distributor_id", String(body.distributor_id));
        return form;
      },
    });
    const batch = data?.batches[0];
    return batch ? { ok: true, batchId: batch.batch_id } : { ok: false, message: problemTitle(error, "") || null };
  } catch {
    return { ok: false, message: null };
  }
}
