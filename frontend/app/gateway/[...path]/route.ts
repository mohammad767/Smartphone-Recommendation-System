import { NextRequest } from "next/server";
import { backend } from "@/lib/server";

type Context = { params: Promise<{ path: string[] }> };
const routes: [RegExp, string[]][] = [
  [/^api\/recommendations\/behavior$/, ["GET", "POST", "PUT", "DELETE"]],
  [
    /^api\/(smartphones(\/(compare|budget-picks|\d+(\/similar)?))?|alerts|favorites|variants\/\d+\/(history|advice)|brands)$/,
    ["GET"],
  ],
  [/^api\/alerts\/\d+$/, ["PUT", "PATCH", "DELETE"]],
  [/^api\/favorites\/\d+$/, ["PUT", "DELETE"]],
  [/^(api\/recommendations\/preview|auth\/request-otp)$/, ["POST"]],
  [/^api\/recommendations\/feedback\/\d+$/, ["PUT"]],
  [/^api\/recommendations\/learning$/, ["PUT", "DELETE"]],
  [/^api\/recommendations\/history$/, ["GET", "POST", "DELETE"]],
  [/^auth\/session$/, ["GET", "POST", "DELETE"]],
  [/^auth\/profile$/, ["GET", "PATCH"]],
  [/^user\/preferences$/, ["GET", "POST", "PATCH"]],
];
async function gateway(req: NextRequest, context: Context) {
  const path = (await context.params).path.join("/");
  const match = routes.find(([pattern]) => pattern.test(path));
  if (!match) return new Response(null, { status: 404 });
  if (!match[1].includes(req.method))
    return new Response(null, {
      status: 405,
      headers: { Allow: match[1].join(", ") },
    });
  if (
    req.body &&
    !req.headers.get("content-type")?.startsWith("application/json")
  )
    return new Response(null, { status: 415 });
  if (Number(req.headers.get("content-length")) > 16384)
    return new Response(null, { status: 413 });
  const headers = new Headers({ Accept: "application/json" });
  for (const name of ["origin", "x-csrftoken", "content-type", "referer"]) {
    const value = req.headers.get(name);
    if (value) headers.set(name, value);
  }
  // Enable only behind an ingress that overwrites X-Real-IP on every request.
  const realIP = req.headers.get("x-real-ip");
  if (process.env.OTP_TRUST_INGRESS === "1" && realIP)
    headers.set("X-Real-IP", realIP);
  const cookie = req.cookies
    .getAll()
    .filter((c) => ["sessionid", "csrftoken"].includes(c.name))
    .map((c) => c.name + "=" + c.value)
    .join("; ");
  if (cookie) headers.set("Cookie", cookie);
  try {
    const response = await fetch(
      backend() + "/" + path + "/" + req.nextUrl.search,
      {
        headers,
        method: req.method,
        body: ["GET", "HEAD"].includes(req.method)
          ? undefined
          : await req.arrayBuffer(),
        cache: "no-store",
        redirect: "manual",
        signal: AbortSignal.timeout(20000),
      },
    );
    const output = new Headers({ "Cache-Control": "private, no-store" });
    for (const key of [
      "content-type",
      "x-request-id",
      "retry-after",
      "x-otp-resend-after",
    ]) {
      const v = response.headers.get(key);
      if (v) output.set(key, v);
    }
    for (const val of response.headers.getSetCookie())
      output.append("set-cookie", val);
    return new Response(response.body, {
      headers: output,
      status: response.status,
    });
  } catch {
    return Response.json({ detail: "Backend unavailable" }, { status: 502 });
  }
}
export {
  gateway as GET,
  gateway as POST,
  gateway as PUT,
  gateway as DELETE,
  gateway as PATCH,
};
