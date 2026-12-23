import { expect, test } from "vitest";
import { totp } from "./totp";

// RFC 6238, appendix B: the SHA-1 secret is the ASCII "12345678901234567890" (base32 below). The
// RFC lists 8-digit codes 94287082 and 07081804; the last 6 digits are the 6-digit codes.
const SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ";

test("RFC 6238 test vectors, 6 digits", async () => {
  expect(await totp(SECRET, 59)).toBe("287082");
  expect(await totp(SECRET, 1111111109)).toBe("081804");
});

test("a secret in lower case or with padding gives the same code", async () => {
  expect(await totp(`${SECRET.toLowerCase()}====`, 59)).toBe("287082");
});
