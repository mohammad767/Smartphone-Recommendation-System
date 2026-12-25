"use client";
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
