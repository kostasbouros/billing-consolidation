/** The most serial numbers a list may hold; the server refuses more. */
export const MAX_SERIALS = 1000;

/** The different serials of a pasted list, as the server compares them: without spaces, in capitals. */
export const serialsOf = (text: string): string[] =>
  [...new Set(text.split(/[\n,;\t]/).map((s) => s.replace(/\s+/g, "").toUpperCase()).filter(Boolean))];
