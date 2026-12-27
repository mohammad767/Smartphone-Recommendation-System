"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { usePathname, useRouter } from "next/navigation";
import type { Alert, Brand, Phone, Session } from "./types";

export type Captcha = { captcha_id: string; captcha_image: string };
export class Failure extends Error {
  constructor(
    public status: number,
    message: string,
    public challenge?: Captcha,
    public retry = 0,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
  csrf?: string,
  onSuccess?: (headers: Headers) => void,
): Promise<T> {
  const r = await fetch("/gateway/" + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(csrf ? { "X-CSRFToken": csrf } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
  });
  if (!r.ok) {
    const retry = Number(r.headers.get("retry-after"));
    const msg: Record<number, string> = {
      400: "اطلاعات واردشده را بررسی کنید.",
      401: "برای ادامه وارد حساب شوید.",
      403: "نشست معتبر نیست. صفحه را تازه کنید.",
      404: "موردی پیدا نشد.",
      409: "این مورد قبلاً ثبت شده است.",
      429:
        retry > 0
          ? "لطفاً " + retry.toLocaleString("fa-IR") + " ثانیه دیگر تلاش کنید."
          : "تعداد درخواست‌ها زیاد است. کمی بعد تلاش کنید.",
      503:
        path === "auth/request-otp"
          ? body && typeof body === "object" && "email" in body
            ? "ارسال ایمیل فعلاً ممکن نیست. کمی بعد دوباره امتحان کنید."
            : "ارسال پیامک در دسترس نیست. تنظیمات درگاه پیامک را بررسی کنید."
          : "سرویس فعلاً در دسترس نیست.",
    };
    if (r.status === 403 && path.startsWith("auth/")) {
      const data = await r.json().catch(() => null);
      if (data?.detail === "captcha_required")
        throw new Failure(
          403,
          "عدد داخل تصویر را وارد کن و دوباره تلاش کن.",
          data,
        );
    }
    throw new Failure(
      r.status,
      msg[r.status] || "ارتباط با سرور برقرار نشد.",
      undefined,
      retry,
    );
  }
  onSuccess?.(r.headers);
  return r.status === 204 ? (undefined as T) : await r.json();
}
export const data = async <T>(path: string) =>
  (await api<{ data: T }>(path)).data;
export function useSession() {
  return useQuery({
    queryKey: ["session"],
    queryFn: () => api<Session>("auth/session"),
    staleTime: 60000,
  });
}
export function usePhones(search = "available_only=1", owner?: number) {
  return useQuery({
    queryKey: owner
      ? ["private", "suggestions", "market", owner, search]
      : ["phones", search],
    queryFn: () => data<Phone[]>("api/smartphones?" + search),
  });
}
export function useBrands() {
  return useQuery({
    queryKey: ["brands"],
    queryFn: () => data<Brand[]>("api/brands"),
  });
}
export function useAlerts() {
  const { data: s } = useSession();
  return useQuery({
    queryKey: ["private", "alerts", s?.user?.id],
    queryFn: () => data<Alert[]>("api/alerts"),
    enabled: !!s?.user,
    refetchInterval: 60000,
  });
}
export function useFavorites() {
  const { data: s } = useSession(),
    client = useQueryClient(),
    router = useRouter(),
    path = usePathname();
  const query = useQuery({
    queryKey: ["private", "favorites", s?.user?.id],
    queryFn: () => data<Phone[]>("api/favorites"),
    enabled: !!s?.user,
  });
  const saved = (id: number) => !!query.data?.some((item) => item.id === id);
  async function toggle(id: number) {
    if (!s?.user) {
      router.push(
        "/login?next=" + encodeURIComponent(path + window.location.search),
      );
      return;
    }
    const exists = saved(id);
    try {
      await api(
        "api/favorites/" + id,
        exists ? "DELETE" : "PUT",
        undefined,
        s.csrf,
      );
      await client.invalidateQueries({ queryKey: ["private", "favorites"] });
      await client.invalidateQueries({ queryKey: ["private", "suggestions"] });
      toast.success(
        exists ? "از علاقه‌مندی‌ها حذف شد" : "به علاقه‌مندی‌ها اضافه شد",
      );
    } catch (e) {
      report(e);
    }
  }
  return { query, saved, toggle };
}
export const report = (error: unknown) =>
  toast.error(
    error instanceof Failure ? error.message : "اتصال به سرور برقرار نشد.",
  );
