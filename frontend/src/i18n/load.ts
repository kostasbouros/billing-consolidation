import { api } from "../api/client";
import { addTexts } from "./index";

/** Fetches the added languages and corrections (ADR 0008). Without them the built-in strings stay:
 * if the server cannot be reached, the screens say so themselves. */
export async function loadTexts(): Promise<void> {
  const { data } = await api.GET("/api/v1/ui-texts").catch(() => ({ data: undefined }));
  if (data) addTexts(data.texts);
}
