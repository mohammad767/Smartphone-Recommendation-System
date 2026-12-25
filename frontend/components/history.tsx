"use client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ResponsiveContainer,
} from "recharts";
import { History, date, num, source } from "@/lib/types";
import { data } from "@/lib/api";
import { Retry, Price } from "./cards";
import { ChartNoAxesCombined } from "lucide-react";
export default function HistoryChart({ id }: { id: number }) {
  const {
    data: points = [],
    isPending,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["history", id],
    queryFn: () => data<History[]>("api/variants/" + id + "/history"),
  });
  const [chosen, setChosen] = useState("");
  const providers = Array.from(new Set(points.map((p) => p.source)));
  const list = points
    .filter((p) => p.source === (chosen || providers[0]))
    .map((p) => ({ ...p, time: Date.parse(p.observed_at) }));
  return (
    <section className="panel">
      <div className="between flex-wrap">
        <h2>
          <ChartNoAxesCombined />
          تغییرات قیمت
        </h2>
        {!!providers.length && (
          <select
            className="select"
            style={{ width: "auto" }}
            aria-label="منبع قیمت"
            value={chosen || providers[0]}
            onChange={(e) => setChosen(e.target.value)}
          >
            {providers.map((p) => (
              <option key={p} value={p}>
                {source(p)}
              </option>
            ))}
          </select>
        )}
      </div>
      {isPending ? (
        <p>در حال دریافت…</p>
      ) : isError ? (
        <Retry retry={refetch} />
      ) : !list.length ? (
        <p className="muted mt-6">
          برای این نسخه قیمت تأییدشده‌ای ثبت نشده است.
        </p>
      ) : (
        <>
          {list.length > 1 ? (
            <>
              <div className="chart">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart
                    data={list}
                    margin={{ top: 12, left: 10, right: 14 }}
                  >
                    <defs>
                      <linearGradient id="tint" x1="0" y1="0" x2="0" y2="1">
                        <stop
                          offset="0%"
                          stopColor="#0cae91"
                          stopOpacity=".33"
                        />
                        <stop
                          offset="100%"
                          stopColor="#0cae91"
                          stopOpacity=".02"
                        />
                      </linearGradient>
                    </defs>
                    <CartesianGrid
                      stroke="var(--line)"
                      strokeDasharray="4 5"
                      vertical={false}
                    />
                    <XAxis
                      dataKey="time"
                      type="number"
                      domain={["dataMin", "dataMax"]}
                      minTickGap={55}
                      tickFormatter={(ms) =>
                        new Date(ms).toLocaleDateString("fa-IR", {
                          day: "numeric",
                          month: "short",
                        })
                      }
                      tick={{ fill: "var(--muted)" }}
                    />
                    <YAxis
                      domain={["auto", "auto"]}
                      tickFormatter={(v) => num(v / 1e6)}
                      tick={{ fill: "var(--muted)" }}
                    />
                    <Tooltip
                      formatter={(v) => [num(Number(v)) + " تومان", "قیمت"]}
                      labelFormatter={(ms) =>
                        new Date(Number(ms)).toLocaleString("fa-IR")
                      }
                      contentStyle={{
                        background: "var(--paper)",
                        borderRadius: "12px",
                        direction: "rtl",
                      }}
                    />
                    <Area
                      type="linear"
                      dataKey="price"
                      stroke="#009780"
                      strokeWidth={3}
                      fill="url(#tint)"
                      dot={{ r: 3 }}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
              <small>واحد محور عمودی میلیون تومان است.</small>
            </>
          ) : (
            <p className="muted mt-6">
              فقط یک قیمت ثبت شده است. نمودار پس از تغییر بعدی نمایش داده
              می‌شود.
            </p>
          )}
          <div className="between my-3">
            <span>آخرین قیمت ثبت‌شده</span>
            <Price price={list[list.length - 1].price} />
          </div>
          <details>
            <summary>سوابق ({num(list.length)})</summary>
            <dl className="max-h-52 overflow-auto">
              {list
                .slice()
                .reverse()
                .map((p, i) => (
                  <div key={i}>
                    <dt>{date(p.observed_at)}</dt>
                    <dd>{num(p.price)} تومان</dd>
                  </div>
                ))}
            </dl>
          </details>
        </>
      )}
    </section>
  );
}
