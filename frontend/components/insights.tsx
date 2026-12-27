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
      {best && !results.learning.enabled && (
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
          await client.invalidateQueries({
            queryKey: ["private", "suggestions"],
          });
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
  const client = useQueryClient();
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
              await client.invalidateQueries({
                queryKey: ["private", "suggestions"],
              });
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

export function LearningPanel({ results }: { results: Results }) {
  const { data: session } = useSession();
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const { enabled, base, preferences, searches, votes, favorites } =
    results.learning;
  const total =
    preferences + searches + votes + favorites + results.learning.interactions;
  const rows = Object.entries(results.weights).map(([key, weight]) => ({
    title: weights[(key + "_weight") as keyof Weights],
    weight,
    original: base[key],
    delta: weight - base[key],
  }));
  const strongest = [...rows].sort((a, b) => b.delta - a.delta)[0];
  async function change(reset: boolean) {
    if (!session?.user) return;
    if (
      reset &&
      !window.confirm(
        "اثر انتخاب‌های قبلی پاک شود؟ تنظیمات، علاقه‌مندی‌ها و نتایج ذخیره‌شده باقی می‌مانند.",
      )
    )
      return;
    setBusy(true);
    try {
      await api(
        "api/recommendations/learning",
        reset ? "DELETE" : "PUT",
        reset ? undefined : { enabled: !enabled },
        session.csrf,
      );
      await client.invalidateQueries({ queryKey: ["private", "behavior"] });
      await client.invalidateQueries({ queryKey: ["private", "suggestions"] });
      toast.success(
        reset
          ? "اثر سابقه پاک شد"
          : enabled
            ? "فقط انتخاب فعلی اعمال می‌شود"
            : "شخصی‌سازی فعال شد",
      );
    } catch (e) {
      report(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="learning" aria-label="شخصی‌سازی پیشنهادها">
      <div className="between flex-wrap gap-2">
        <div>
          <h2>{enabled ? "اثر انتخاب‌های قبلی شما" : "شخصی‌سازی خاموش است"}</h2>
          <p className="subtle" aria-live="polite">
            {!enabled
              ? "فقط تنظیمات فعلی در پیشنهادها اثر دارند."
              : !total
                ? "برای شخصی‌تر شدن نتایج، اولویت‌هایت را ذخیره کن یا به گوشی‌ها رأی بده."
                : strongest?.delta > 0
                  ? "وزن " +
                    strongest.title +
                    " از " +
                    num(strongest.original) +
                    "٪ به " +
                    num(strongest.weight) +
                    "٪ رسید."
                  : "وزن اولویت‌های فعلی تغییر نکرده است."}
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          disabled={busy}
          onClick={() => change(false)}
        >
          {enabled ? "فقط انتخاب فعلی" : "فعال کردن شخصی‌سازی"}
        </Button>
      </div>
      {enabled && (
        <details>
          <summary>پیشنهادها چطور شخصی شدند؟</summary>
          <p className="subtle">
            {num(preferences)} تنظیم ذخیره‌شده · {num(searches)} جست‌وجوی
            ذخیره‌شده · {num(votes)} رأی · {num(favorites)} علاقه‌مندی
          </p>
          {!!results.learning.interactions && (
            <p className="subtle">
              {num(results.learning.interactions)} مدل بررسی‌شده ·{" "}
              {num(results.learning.session_models)} مدل در نیم ساعت اخیر همین
              نشست
            </p>
          )}
          <div className="learning-grid">
            {rows.map(({ title, weight, original }) => (
              <div key={title}>
                <div className="between">
                  <b>{title}</b>
                  <strong>{num(weight)}٪</strong>
                </div>
                <progress aria-label={title} value={weight} max={100} />
                <small>وزن اولیه {num(original)}٪</small>
              </div>
            ))}
          </div>
          <p className="subtle">
            انتخاب‌های تازه‌تر اثر بیشتری دارند. هر رأی جای علاقه‌مندی همان مدل
            را می‌گیرد. اولویت صفر و بازهٔ قیمت تغییر نمی‌کنند.
          </p>
          {total > 0 && (
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              onClick={() => change(true)}
            >
              پاک کردن اثر سابقه
            </Button>
          )}
        </details>
      )}
    </section>
  );
}
