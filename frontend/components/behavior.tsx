"use client";
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, report, useSession } from "@/lib/api";
import { num } from "@/lib/types";
import { Button } from "./ui/button";
import { Retry } from "./cards";

const path = "api/recommendations/behavior";
type Settings = {
  collaborative: boolean;
  enabled: boolean;
  learning: boolean;
  count: number;
};

function useBehavior() {
  const { data: s } = useSession();
  return useQuery({
    queryKey: ["private", "behavior", s?.user?.id],
    enabled: !!s?.user,
    queryFn: () => api<Settings>(path),
  });
}

export function useObservation(kind: "view" | "compare", ids: number[]) {
  const { data: s } = useSession(),
    settings = useBehavior();
  const key = ids.join(",");
  const enabled = !!(
    s?.user &&
    settings.data?.enabled &&
    settings.data.learning
  );
  const csrf = s?.csrf;
  useEffect(() => {
    if (!enabled || !key || !csrf) return;
    const pending = window.setTimeout(() => {
      if (document.visibilityState === "visible")
        void api(
          path,
          "POST",
          { kind, ids: key.split(",").map(Number) },
          csrf,
        ).catch(() => {});
    }, 1000);
    return () => window.clearTimeout(pending);
  }, [enabled, kind, key, csrf]);
}

export function BehaviorSettings() {
  const q = useBehavior(),
    { data: s } = useSession(),
    client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const enabled = q.data?.enabled;
  async function change(reset = false, collaborative?: boolean) {
    if (!s?.user || !q.data) return;
    if (
      collaborative === undefined &&
      (reset || enabled) &&
      !window.confirm(
        "سابقهٔ رفتار پاک شود؟ علاقه‌مندی‌ها و هشدارهای شما باقی می‌مانند.",
      )
    )
      return;
    setBusy(true);
    try {
      await api(
        path,
        reset ? "DELETE" : "PUT",
        reset
          ? undefined
          : collaborative !== undefined
            ? { enabled: true, collaborative }
            : { enabled: !enabled },
        s.csrf,
      );
      await client.invalidateQueries({ queryKey: ["private", "behavior"] });
      await client.invalidateQueries({ queryKey: ["private", "suggestions"] });
    } catch (e) {
      report(e);
    } finally {
      setBusy(false);
    }
  }
  if (q.isError) return <Retry retry={q.refetch} />;
  if (!q.data) return null;
  return (
    <section className="learning" aria-label="حریم خصوصی پیشنهادها">
      <h2>یادگیری از رفتار من</h2>
      <p className="subtle">
        با اجازهٔ شما، بازدیدها، مقایسه‌ها، علاقه‌مندی‌ها، رأی‌ها، هشدارها، قیمت
        و ترتیب پیشنهادها تا ۹۰ روز برای بهبود و ارزیابی پیشنهادها ذخیره
        می‌شوند. خاموش کردن این گزینه سابقهٔ رفتار را پاک می‌کند.
      </p>
      <p role="status">
        {enabled
          ? q.data.learning
            ? "فعال"
            : "متوقف تا فعال شدن شخصی‌سازی"
          : "خاموش"}{" "}
        · {num(q.data.count)} تعامل ثبت‌شده
      </p>
      {enabled && (
        <div className="stack">
          <label>
            <input
              type="checkbox"
              checked={q.data.collaborative}
              disabled={busy}
              onChange={(e) => change(false, e.target.checked)}
            />{" "}
            مشارکت در پیشنهادهای گروهی
          </label>
          <small>
            با فعال‌کردن این گزینه، رفتارهای بعدی شما برای آموزش و سنجش مدل
            پیشنهاد به کاربران با سلیقهٔ مشابه استفاده می‌شود. با لغو رضایت، اثر
            مدل تا آموزش دوباره حذف می‌شود.
          </small>
        </div>
      )}
      <div className="row flex-wrap">
        <Button disabled={busy} onClick={() => change()}>
          {enabled ? "توقف و حذف سابقه" : "فعال کردن ثبت رفتار"}
        </Button>
        {enabled && (
          <Button
            disabled={busy}
            variant="outline"
            onClick={() => change(true)}
          >
            پاک کردن سابقهٔ رفتار
          </Button>
        )}
      </div>
    </section>
  );
}
