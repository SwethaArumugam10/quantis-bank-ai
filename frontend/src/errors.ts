import { ApiError } from "./api";
export function describe(e: unknown): string {
  if (e instanceof ApiError) return e.correlationId ? `${e.message} (ref ${e.correlationId.slice(0, 8)})` : e.message;
  return "Unexpected error";
}