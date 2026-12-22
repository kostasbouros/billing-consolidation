// The little of Node the browser tests use, declared here instead of adding @types/node.
declare const process: { env: Record<string, string | undefined> };

declare module "node:fs/promises" {
  export function readFile(path: string, encoding: "utf8"): Promise<string>;
  export function writeFile(path: string, data: string): Promise<void>;
  export function mkdir(path: string, options: { recursive: true }): Promise<unknown>;
}
