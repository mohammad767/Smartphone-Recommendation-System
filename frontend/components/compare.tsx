"use client";
import { useObservation } from "./behavior";
import { presets, usePreferences } from "./wizard";
import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { X, GitCompareArrows, Plus } from "lucide-react";
import { useCompare } from "@/lib/compare";
import { data, usePhones } from "@/lib/api";
import { Phone, num, memory } from "@/lib/types";
import { Retry, Photo, Price, Empty } from "./cards";
import { Button } from "./ui/button";
const specs: [string, (p: Phone) => string | number | undefined][] = [
  ["حافظه و رم", memory],
  ["تراشه", (p) => p.chipset.name],
  ["باتری", (p) => num(p.battery_mah) + " mAh"],
  ["شارژ", (p) => (p.fast_charging_w ? num(p.fast_charging_w) + " W" : "—")],
  ["دوربین اصلی", (p) => num(p.main_camera_mp) + " MP"],
  ["پنل", (p) => p.display_type.replaceAll("_", " ")],
  ["نوسازی", (p) => num(p.display_refresh_hz) + " Hz"],
  ["عملکرد از ۱۰۰", (p) => p.performance_score],
  ["باتری از ۱۰۰", (p) => p.battery_score],
  ["نمایشگر از ۱۰۰", (p) => p.display_score],
  ["دوربین از ۱۰۰", (p) => p.camera_score],
];
export function Compare() {
  const { ids, toggle, clear } = useCompare(),
    all = usePhones("available_only=0");
  const [different, setDifferent] = useState(false);
  const q = useQuery({
    queryKey: ["compare", ids],
    enabled: ids.length >= 2,
    queryFn: () =>
      data<(Phone & { verified_primary_price: number | null })[]>(
        "api/smartphones/compare?ids=" + ids.join(","),
      ),
  });
  const rows = q.data || [];
  useObservation(
    "compare",
    rows.map((p) => p.id),
  );
  const preferences = usePreferences().data;
  const [profile, setProfile] = useState("0");
  const factors =
    profile === "saved" && preferences
      ? [
          preferences.camera_weight,
          preferences.performance_weight,
          preferences.battery_weight,
          preferences.display_weight,
        ]
      : (presets[+profile] || presets[0]).v;
  const scores = rows.map((p) => {
    const values = [
      p.camera_score,
      p.performance_score,
      p.battery_score,
      p.display_score,
    ];
    const avg =
      factors.reduce((n, w, i) => n + w * (values[i] ?? 0), 0) /
      factors.reduce((n, w) => n + w, 0);
    const bonus =
      profile === "saved" && preferences?.preferred_brand?.id === p.brand.id
        ? 10
        : 0;
    return Math.round(Math.min(100, avg + bonus) * 100) / 100;
  });
  const utility = rows.map((p, i) =>
    p.verified_primary_price
      ? (scores[i] * 1000000) / p.verified_primary_price
      : null,
  );
  const criteria = ["دوربین", "عملکرد", "باتری", "نمایشگر"];
  const values = rows.map((p) => [
    p.camera_score,
    p.performance_score,
    p.battery_score,
    p.display_score,
  ]);
  const tradeoffs = rows.map((p, i) => {
    const gaps = criteria
      .flatMap((label, k) => {
        const score = values[i][k];
        const others = values
          .filter((_, index) => index !== i)
          .map((r) => r[k])
          .filter((n): n is number => n != null);
        if (score == null || !others.length || !factors[k]) return [];
        const delta = score - others.reduce((a, b) => a + b, 0) / others.length;
        return [{ label, delta, impact: delta * factors[k] }];
      })
      .sort((a, b) => b.impact - a.impact);
    const strong = gaps[0],
      weak = gaps.at(-1);
    const price = p.verified_primary_price;
    const otherPrices = rows
      .filter((r) => r.id !== p.id)
      .map((r) => r.verified_primary_price)
      .filter((n): n is number => n !== null);
    const difference =
      price && otherPrices.length ? price - Math.min(...otherPrices) : null;
    return (
      <li key={p.id}>
        <bdi>{p.name}</bdi>
        {strong?.delta > 0 && (
          <span>
            {" "}
            · مزیت در {strong.label} با {num(strong.delta)} امتیاز بیشتر
          </span>
        )}
        {weak && weak.delta < 0 && (
          <span>
            {" "}
            · ضعف در {weak.label} با {num(-weak.delta)} امتیاز کمتر
          </span>
        )}
        {strong && weak && strong.delta === 0 && weak.delta === 0 && (
          <span> · امتیازهای برابر</span>
        )}
        {difference !== null && (
          <span>
            {" "}
            ·{" "}
            {difference === 0
              ? "هم‌قیمت"
              : num(Math.abs(difference)) +
                " تومان " +
                (difference > 0 ? "گران‌تر" : "ارزان‌تر")}{" "}
            از ارزان‌ترین رقیب دارای قیمت
          </span>
        )}
      </li>
    );
  });
  const winners = rows.filter((_, i) => scores[i] === Math.max(...scores));
  const prices = utility.filter((v): v is number => v !== null);
  const topValue = rows.filter((_, i) => utility[i] === Math.max(...prices));
  return (
    <>
      <h1>مقایسه گوشی‌ها</h1>
      <p className="muted">
        دو تا چهار مدل را انتخاب کنید. امتیازها و مشخصات مربوط به نسخهٔ اصلی هر
        مدل است.
      </p>
      <div className="panel fields">
        <div className="between flex-wrap">
          <div className="row">
            <GitCompareArrows />
            <b>{num(ids.length)} از ۴ گوشی</b>
          </div>
          {ids.length > 0 && (
            <Button variant="ghost" onClick={clear}>
              حذف همه
            </Button>
          )}
        </div>
        {all.isError ? (
          <Retry retry={all.refetch} />
        ) : (
          ids.length < 4 && (
            <label>
              افزودن گوشی
              <select
                aria-label="افزودن گوشی"
                value=""
                onChange={(e) => toggle(+e.target.value)}
              >
                <option value="" disabled>
                  از بین مدل‌ها انتخاب کنید
                </option>
                {all.data
                  ?.filter((p) => !ids.includes(p.id))
                  .sort((a, b) => a.name.localeCompare(b.name))
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
              </select>
            </label>
          )
        )}
        <div className="row flex-wrap">
          {ids.map((id) => (
            <Button variant="outline" key={id} onClick={() => toggle(id)}>
              {all.data?.find((p) => p.id === id)?.name || id}
              <X size={15} />
            </Button>
          ))}
        </div>
        {ids.length > 1 && (
          <label className="check">
            <input
              type="checkbox"
              checked={different}
              onChange={(e) => setDifferent(e.target.checked)}
            />{" "}
            فقط تفاوت‌ها
          </label>
        )}
      </div>
      {rows.length >= 2 && (
        <section className="panel fields mb-4">
          <label>
            نوع استفاده برای مقایسه
            <select
              value={profile}
              onChange={(e) => setProfile(e.target.value)}
            >
              {presets.map((p, i) => (
                <option key={i} value={i}>
                  {p.label}
                </option>
              ))}
              {preferences && (
                <option value="saved">اولویت‌های ذخیره‌شده</option>
              )}
            </select>
          </label>
          <p>
            بالاترین امتیاز مشخصات ·{" "}
            <bdi className="text-accent">
              {winners.map((p) => p.name).join("، ")}
            </bdi>{" "}
            · {num(Math.max(...scores))} از ۱۰۰
          </p>
          {prices.length >= 2 && (
            <p>
              بیشترین امتیاز به ازای قیمت ·{" "}
              <bdi>{topValue.map((p) => p.name).join("، ")}</bdi>
            </p>
          )}
          <h3>مزیت و ضعف با اولویت شما</h3>
          <small>
            اختلاف امتیاز هر معیار با میانگین سایر گوشی‌های انتخابی سنجیده
            می‌شود. وزن معیارها تعیین می‌کند کدام اختلاف مهم‌تر است.
          </small>
          <ul className="stack">{tradeoffs}</ul>
          <small>
            این مقایسه برای نسخهٔ اصلی و بدون محدودیت بودجه است. فقط قیمت
            تأییدشده در مقایسهٔ ارزش خرید لحاظ می‌شود.
          </small>
        </section>
      )}
      {ids.length < 2 ? (
        <Empty text="برای شروع مقایسه حداقل دو گوشی انتخاب کنید.">
          <Link href="/market" className="row">
            <Plus />
            انتخاب از بازار
          </Link>
        </Empty>
      ) : q.isError ? (
        <Retry retry={q.refetch} />
      ) : q.isPending ? (
        <div className="skeleton" />
      ) : (
        <div className="compare-scroll panel">
          <table className="comparison">
            <thead>
              <tr>
                <th>مدل</th>
                {rows.map((p) => (
                  <th key={p.id}>
                    <Link href={"/phones/" + p.id}>
                      <Photo p={p} />
                      <b dir="auto">{p.name}</b>
                    </Link>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr>
                <th>امتیاز با اولویت شما</th>
                {scores.map((v, i) => (
                  <td
                    key={i}
                    className={v === Math.max(...scores) ? "best" : ""}
                  >
                    {num(v)}
                  </td>
                ))}
              </tr>
              <tr>
                <th>امتیاز به ازای میلیون تومان</th>
                {utility.map((v, i) => (
                  <td
                    key={i}
                    className={
                      prices.length >= 2 && v === Math.max(...prices)
                        ? "best"
                        : ""
                    }
                  >
                    {v === null ? "—" : num(v)}
                  </td>
                ))}
              </tr>
              <tr>
                <th>قیمت نسخه اصلی</th>
                {rows.map((p) => (
                  <td key={p.id}>
                    <Price price={p.verified_primary_price} />
                  </td>
                ))}
              </tr>
              {specs.map(([title, get]) => {
                const values = rows.map(get);
                if (different && new Set(values).size === 1) return null;
                return (
                  <tr key={title}>
                    <th>{title}</th>
                    {values.map((v, i) => (
                      <td
                        key={i}
                        className={
                          typeof v === "number" &&
                          v === Math.max(...values.map(Number))
                            ? "best"
                            : ""
                        }
                      >
                        {typeof v === "number" ? num(v) : v}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
          <small>امتیاز عملکرد گوشی‌های فاقد بنچمارک تخمینی است.</small>
        </div>
      )}
    </>
  );
}
