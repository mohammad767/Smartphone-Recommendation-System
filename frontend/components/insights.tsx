"use client";
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, report, useSession } from "@/lib/api";
import {
  Match,
  Results,
  Weights,
  weights,
  memory,
  num,
  date,
  phoneLink,
} from "@/lib/types";
import { Button } from "./ui/button";
import type { Settings } from "./wizard";
import { Retry } from "./cards";

export function Picks({
  results,
  cap,
}: {
  results: Results;
  cap: number | null;
}) {
  const { best, preferred, cheaper, stretch } = results.picks;
  const options: [string, Match | undefined, string][] = [
    [
      best && preferred?.smartphone.id === best.smartphone.id
        ? "بهترین تطابق · برند دلخواه"
        : "بهترین تطابق",
      best,
      "",
    ],
    [
      cheaper && cheaper.smartphone.id === preferred?.smartphone.id
        ? "کم‌هزینه‌تر · برند دلخواه"
        : "گزینهٔ کم‌هزینه‌تر",
      cheaper,
      best && cheaper
        ? num(best.latest_price - cheaper.latest_price) + " تومان صرفه‌جویی"
        : "",
    ],
    ["برند دلخواه", preferred, ""],
    [
      "بالاتر از بودجه",
      stretch,
      cap && stretch ? num(stretch.latest_price - cap) + " تومان بیشتر" : "",
    ],
  ];
  const seen = new Set<number>();
  return (
    <>
      <div className="picks">
        {options.map(([label, m, note]) => {
          if (!m || seen.has(m.smartphone.id)) return null;
          seen.add(m.smartphone.id);
          return (
            <Link
              key={label}
              href={phoneLink(m.smartphone)}
              className={"pick" + (m === stretch ? " stretch" : "")}
            >
              <span>{label}</span>
              <b dir="auto">{m.smartphone.name}</b>
              <small>{memory(m.smartphone)}</small>
              <strong>{num(m.latest_price)} تومان</strong>
              <small>
                {note ||
                  "امتیاز تطابق " + num(m.recommendation_score) + " از ۱۰۰"}
              </small>
            </Link>
          );
        })}
      </div>
      {best && (
        <p className="subtle">
          وزن نهایی اولویت‌ها ·{" "}
          {Object.entries(results.weights)
            .map(
              ([k, v]) =>
                weights[(k + "_weight") as keyof Weights] + " " + num(v) + "٪",
            )
            .join("  ·  ")}
        </p>
      )}
    </>
  );
}

export function Vote({ match }: { match: Match }) {
  const { data: s } = useSession(),
    client = useQueryClient();
  const [busy, setBusy] = useState(false);
  if (!s?.user) return null;
  async function vote(value: number) {
    setBusy(true);
    try {
      await api(
        "api/recommendations/feedback/" + match.smartphone.id,
        "PUT",
        { vote: match.feedback === value ? 0 : value },
        s?.csrf,
      );
      await client.invalidateQueries({ queryKey: ["private", "suggestions"] });
      toast.success("پیشنهادها با بازخورد شما به‌روز شدند");
    } catch (e) {
      report(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div
      className="votes"
      role="group"
      aria-label={"نظر دربارهٔ " + match.smartphone.name}
    >
      {[1, -1].map((n) => (
        <button
          key={n}
          disabled={busy}
          aria-pressed={match.feedback === n}
          onClick={() => vote(n)}
        >
          {n === 1 ? "مناسب من" : "مناسب نیست"}
        </button>
      ))}
    </div>
  );
}

const historyRoute = "api/recommendations/history";
export function SaveResults({ value }: { value: Settings }) {
  const { data: s } = useSession(),
    client = useQueryClient();
  const [busy, setBusy] = useState(false);
  if (!s?.user) return null;
  return (
    <Button
      variant="outline"
      disabled={busy}
      onClick={async () => {
        setBusy(true);
        try {
          await api(historyRoute, "POST", value, s.csrf);
          await client.invalidateQueries({ queryKey: ["private", "history"] });
          toast.success("تا پنج مدل با بالاترین تطابق در حساب شما ذخیره شدند");
        } catch (e) {
          report(e);
        } finally {
          setBusy(false);
        }
      }}
    >
      ذخیره بهترین تطابق‌ها
    </Button>
  );
}

type Saved = {
  id: number;
  created_at: string;
  preferences: Settings;
  results: {
    name: string;
    id: number;
    price: number;
    score: number;
    ram_gb: number;
    storage_gb: number;
  }[];
};
export function SavedResults() {
  const { data: s } = useSession();
  const q = useQuery({
    enabled: !!s?.user,
    queryKey: ["private", "history", s?.user?.id],
    queryFn: () => api<Saved[]>(historyRoute),
  });
  if (q.isError) return <Retry retry={q.refetch} />;
  if (!q.data?.length) return null;
  return (
    <section className="panel rec-history">
      <div className="between flex-wrap">
        <h2>تاریخچهٔ پیشنهادهای ذخیره‌شده</h2>
        <Button
          variant="ghost"
          onClick={async () => {
            if (!window.confirm("همهٔ پیشنهادهای ذخیره‌شده پاک شوند؟")) return;
            try {
              await api(historyRoute, "DELETE", undefined, s?.csrf);
              await q.refetch();
            } catch (e) {
              report(e);
            }
          }}
        >
          پاک کردن تاریخچه
        </Button>
      </div>
      <p className="subtle">
        قیمت‌ها مربوط به زمان ذخیره هستند. برای دیدن قیمت امروز روی نام مدل
        بزنید.
      </p>
      {q.data.map((h) => (
        <details key={h.id}>
          <summary>
            {date(h.created_at)} · {h.results[0]?.name || "بدون نتیجه"} ·{" "}
            {h.preferences.max_price
              ? "تا " + num(h.preferences.max_price) + " تومان"
              : "بدون سقف قیمت"}
          </summary>
          {h.results.map((r) => (
            <Link
              key={r.id}
              href={
                "/phones/" +
                r.id +
                "?ram=" +
                r.ram_gb +
                "&storage=" +
                r.storage_gb
              }
            >
              <bdi>{r.name}</bdi> · {memory(r)} · {num(r.price)} تومان · امتیاز{" "}
              {num(r.score)}
            </Link>
          ))}
        </details>
      ))}
    </section>
  );
}
