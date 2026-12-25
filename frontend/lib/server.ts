import "server-only";
export function backend() {
  return process.env.BACKEND_URL || "http://127.0.0.1:8000";
}
