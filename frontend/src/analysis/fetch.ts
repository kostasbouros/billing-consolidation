import type { PageAnswer } from "./table";

/** At most this many rows per page (the API's limit). */
export const PAGE = 200;

type Answer<T> = Promise<{ data?: T; response: Response }>;

/** One page of a cursor-paged list, or the status it failed with. */
export async function paged<T>(call: Answer<{ items: T[]; next_cursor?: string | null }>): Promise<PageAnswer<T>> {
  const { data, response } = await call;
  return data ? { items: data.items, next_cursor: data.next_cursor ?? null } : { failed: true, status: response.status };
}

/** A list the API sends whole, as a single last page. */
export async function whole<T>(call: Answer<T[]>): Promise<PageAnswer<T>> {
  const { data, response } = await call;
  return data ? { items: data, next_cursor: null } : { failed: true, status: response.status };
}
