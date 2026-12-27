"use client";
import { useQuery } from "@tanstack/react-query";
import { data } from "@/lib/api";
import { num, Phone, source } from "@/lib/types";
import { Card, Retry, Loading } from "./cards";

type Insight = {
  status: "insufficient" | "low" | "high" | "typical" | "unavailable";
  current: number | null;
  source: string | null;
  days: number;
  median: number | null;
  minimum: number | null;
  change_pct: number | null;
  trend: number | null;
};
const titles = {
  insufficient: "برای تشخیص روند هنوز داده کافی نیست",
  low: "قیمت فعلی برای خرید مناسب‌تر از معمول است",
  high: "قیمت فعلی بالاتر از معمول است",
  typical: "قیمت در محدودهٔ معمول است",
  unavailable: "قیمت روز این نسخه در دسترس نیست",
};
export function PriceAdvice({ id }: { id: number }) {
  const q = useQuery({
    queryKey: ["advice", id],
    queryFn: () => data<Insight>("api/variants/" + id + "/advice"),
  });
  if (q.isError) return <Retry retry={q.refetch} />;
  const a = q.data;
  if (!a) return <p role="status">بررسی روند قیمت…</p>;
  return (
    <section className="learning" aria-label="راهنمای زمان خرید">
      <h3>{titles[a.status]}</h3>
      {a.status === "unavailable" ? (
        <p>گزینه‌های جایگزین را پایین صفحه ببینید.</p>
      ) : a.status === "insufficient" ? (
        <p>
          برای مقایسه، به تغییر قیمت همین نسخه و منبع در دست‌کم سه روز متفاوت از
          ۳۰ روز گذشته نیاز داریم.
        </p>
      ) : (
        <>
          <p>
            قیمت فعلی {num(a.current!)} تومان،{" "}
            {a.change_pct === 0
              ? "برابر با"
              : num(Math.abs(a.change_pct!)) +
                "٪ " +
                (a.change_pct! < 0 ? "کمتر از" : "بیشتر از")}{" "}
            میانهٔ {num(a.median!)} تومان است.
          </p>
          <p>
            کمترین قیمت پایانی ثبت‌شده {num(a.minimum!)} تومان ·{" "}
            {a.trend === 0
              ? "بدون تغییر"
              : num(Math.abs(a.trend!)) +
                "٪ " +
                (a.trend! < 0 ? "کاهش" : "افزایش")}{" "}
            نسبت به میانهٔ سه روز آخر دارای تغییر
          </p>
          {a.status === "high" && (
            <p>اگر عجله ندارید، نزدیک میانهٔ قیمت هشدار بگذارید.</p>
          )}
          <small>
            براساس آخرین قیمت ثبت‌شده در {num(a.days)} روز دارای تغییر از ۳۰ روز
            گذشته برای همین نسخه در {source(a.source!)}. این مقایسه قیمت آینده
            را پیش‌بینی نمی‌کند.
          </small>
        </>
      )}
    </section>
  );
}

type Band = {
  minimum: number;
  maximum: number | null;
  phone: Phone | null;
  score: number | null;
  reason: string | null;
};
export function BudgetPicks() {
  const q = useQuery({
    queryKey: ["budget-picks"],
    queryFn: () => data<Band[]>("api/smartphones/budget-picks"),
  });
  const labels = [
    "تا ۶۰ میلیون",
    "بیش از ۶۰ تا ۱۲۰ میلیون",
    "بیش از ۱۲۰ تا ۲۰۰ میلیون",
    "بیش از ۲۰۰ میلیون",
  ];
  return (
    <section className="section" aria-label="انتخاب بر اساس بودجه">
      <h2>بهترین انتخاب در هر بودجه</h2>
      <p className="subtle mb-4">
        قیمت‌ها به تومان است. برای استفادهٔ روزمره، ۷۵٪ امتیاز از تطابق مشخصات و
        ۲۵٪ از ارزش خرید در همان بازه می‌آید.
      </p>
      {q.isPending ? (
        <Loading />
      ) : q.isError ? (
        <Retry retry={q.refetch} />
      ) : (
        <div className="products">
          {q.data.map((band, i) => (
            <div className="stack" key={band.minimum}>
              <h3>{labels[i]}</h3>
              {band.phone ? (
                <Card phone={band.phone} badge={num(band.score!) + " از ۱۰۰"}>
                  <p className="reason">{band.reason}</p>
                </Card>
              ) : (
                <p className="panel subtle">
                  در این بازه فعلاً قیمت تأییدشده‌ای نداریم.
                </p>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
