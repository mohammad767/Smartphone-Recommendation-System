"use client";
import Link from "next/link";
import { Picks, Vote, SaveResults, LearningPanel } from "./insights";
import { useEffect, useState } from "react";
import {
  useInfiniteQuery,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { motion } from "motion/react";
import {
  Camera,
  BriefcaseBusiness,
  Wallet,
  BatteryFull,
  ArrowLeft,
  ArrowRight,
  Gamepad2,
  BatteryCharging,
  Smartphone,
  Sparkles,
  Save,
  MonitorPlay,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "./ui/button";
import { Card, Empty, More, Loading, Retry } from "./cards";
import { api, data, Failure, report, useBrands, useSession } from "@/lib/api";
import {
  brandName,
  num,
  weights,
  defaults,
  Weights,
  Preferences,
  Results,
} from "@/lib/types";

export type Settings = Weights & {
  min_price: number | null;
  max_price: number | null;
  preferred_brand: number | null;
};
export const initial: Settings = {
  ...defaults,
  min_price: null,
  max_price: null,
  preferred_brand: null,
};
export const setting = (p: Preferences): Settings =>
  ({
    ...Object.fromEntries(
      Object.keys(initial).map((k) => [k, p[k as keyof Preferences]]),
    ),
    preferred_brand: p.preferred_brand?.id || null,
  }) as Settings;
export function usePreferences() {
  const session = useSession();
  return useQuery({
    queryKey: ["private", "preferences", session.data?.user?.id],
    enabled: !!session.data?.user,
    queryFn: async () => {
      try {
        return await data<Preferences>("user/preferences");
      } catch (e) {
        if (e instanceof Failure && e.status === 404) return null;
        throw e;
      }
    },
  });
}
export function SaveSettings({ value }: { value: Settings }) {
  const pref = usePreferences(),
    session = useSession(),
    client = useQueryClient();
  const [busy, setBusy] = useState(false);
  if (!session.data?.user) return null;
  return (
    <Button
      type="button"
      disabled={busy || pref.isPending}
      variant="outline"
      onClick={async () => {
        if (!valid(value)) {
          toast.error("بازه قیمت و اولویت‌ها را بررسی کنید.");
          return;
        }
        setBusy(true);
        try {
          await api(
            "user/preferences",
            pref.data ? "PATCH" : "POST",
            value,
            session.data?.csrf,
          );
          await client.invalidateQueries({
            queryKey: ["private", "preferences"],
          });
          await client.invalidateQueries({
            queryKey: ["private", "suggestions"],
          });
          toast.success("ترجیحات شما ذخیره شد");
        } catch (e) {
          report(e);
        } finally {
          setBusy(false);
        }
      }}
    >
      <Save />
      ذخیره ترجیحات
    </Button>
  );
}
const valid = (s: Settings) =>
  (s.min_price ?? 1) > 0 &&
  (s.max_price ?? 1) > 0 &&
  (!s.max_price || !s.min_price || s.min_price <= s.max_price) &&
  Object.keys(weights).some((k) => s[k as keyof Weights] > 0);
type Controls = { value: Settings; change: (v: Settings) => void };
export function Budget({ value, change }: Controls) {
  return (
    <div className="split">
      {(["min_price", "max_price"] as const).map((key, i) => (
        <label key={key}>
          {i ? "حداکثر" : "حداقل"} قیمت (تومان)
          <input
            type="number"
            inputMode="numeric"
            min="1"
            max="1000000000000"
            placeholder="بدون محدودیت"
            value={value[key] ?? ""}
            onChange={(e) =>
              change({
                ...value,
                [key]: e.target.value ? +e.target.value : null,
              })
            }
          />
        </label>
      ))}
    </div>
  );
}
export function Priorities({ value, change }: Controls) {
  const brands = useBrands();
  return (
    <>
      {Object.entries(weights).map(([field, title]) => {
        const k = field as keyof Weights;
        return (
          <label key={k}>
            <span className="between">
              {title}
              <b className="text-accent">{num(value[k])}</b>
            </span>
            <input
              type="range"
              min="0"
              max="100"
              value={value[k]}
              onChange={(e) => change({ ...value, [k]: +e.target.value })}
            />
          </label>
        );
      })}
      <label>
        برند دلخواه
        <select
          value={value.preferred_brand ?? ""}
          onChange={(e) =>
            change({
              ...value,
              preferred_brand: Number(e.target.value) || null,
            })
          }
        >
          <option value="">ترجیحی ندارم</option>
          {brands.data?.map((b) => (
            <option key={b.id} value={b.id}>
              {brandName(b.name)}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}
export const presets = [
  { label: "استفاده روزمره", icon: Smartphone, v: [50, 50, 50, 50] },
  { label: "عکاسی", icon: Camera, v: [100, 40, 50, 70] },
  { label: "بازی", icon: Gamepad2, v: [10, 100, 65, 90] },
  { label: "فیلم و سریال", icon: MonitorPlay, v: [10, 40, 80, 100] },
  { label: "کاری", icon: BriefcaseBusiness, v: [20, 95, 85, 65] },
  { label: "باتری و شارژ", icon: BatteryFull, v: [15, 35, 100, 35] },
  { label: "اقتصادی", icon: Wallet, v: [35, 65, 75, 45] },
  { label: "سفر", icon: BatteryCharging, v: [75, 30, 100, 40] },
];
const fa = (s: string) =>
  s.replace(/[0-9]/g, (digit) => "۰۱۲۳۴۵۶۷۸۹"[Number(digit)]);
const steps = ["بودجه", "نوع استفاده", "اولویت‌ها"];
export function Wizard() {
  const [step, setStep] = useState(0),
    [s, set] = useState(initial),
    [style, setStyle] = useState(0),
    [stretch, setStretch] = useState(false);
  const pref = usePreferences();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [step]);
  function select(i: number) {
    const [camera_weight, performance_weight, battery_weight, display_weight] =
      presets[i].v;
    set({
      ...s,
      camera_weight,
      performance_weight,
      battery_weight,
      display_weight,
    });
    setStyle(i);
  }
  if (step === 3)
    return (
      <Matches
        stretch={stretch && !!s.max_price}
        economical={presets[style]?.icon === Wallet}
        value={s}
        edit={() => setStep(2)}
        editBudget={() => setStep(0)}
        adjustBudget={(budget) => {
          set({ ...s, ...budget });
          setStretch(false);
        }}
        reset={() => {
          set(initial);
          setStretch(false);
          setStep(0);
          setStyle(0);
        }}
      />
    );
  return (
    <div className="wizard">
      <div className="intro">
        <span className="eyebrow">
          <Sparkles size={17} />
          پیشنهاد هوشمند
        </span>
        <h1>گوشی مناسب خودت رو پیدا کن</h1>
        <p className="muted">در سه مرحله، مدل‌های متناسب با نیازت رو بشناس.</p>
      </div>
      <div className="steps">
        {steps.map((label, i) => (
          <button
            key={i}
            disabled={i > step}
            className={i <= step ? "selected" : ""}
            onClick={() => setStep(i)}
          >
            <b>{num(i + 1)}</b>
            {label}
          </button>
        ))}
      </div>
      <motion.div
        key={step}
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        className="panel fields"
      >
        {step === 0 ? (
          <>
            <h2>چقدر می‌خوای هزینه کنی؟</h2>
            <p className="subtle">یک بازه انتخاب کن یا مبلغ دقیق رو وارد کن.</p>
            <div className="choices">
              {[
                [null, 60000000],
                [60000000, 120000000],
                [120000000, 200000000],
                [200000000, null],
                [null, null],
              ].map(([low, high], i) => (
                <button
                  key={i}
                  aria-pressed={s.min_price === low && s.max_price === high}
                  onClick={() => set({ ...s, min_price: low, max_price: high })}
                >
                  {
                    [
                      "تا ۶۰ میلیون",
                      "۶۰ تا ۱۲۰ میلیون",
                      "۱۲۰ تا ۲۰۰ میلیون",
                      "بیش از ۲۰۰ میلیون",
                      "بدون محدودیت",
                    ][i]
                  }
                </button>
              ))}
            </div>
            <Budget value={s} change={set} />
            {!!s.max_price && (
              <label className="row">
                <input
                  type="checkbox"
                  checked={stretch}
                  onChange={(e) => setStretch(e.target.checked)}
                />
                اگر گزینهٔ بهتری هست، تا ۱۰٪ بالاتر از بودجه را هم جداگانه نشان
                بده
              </label>
            )}
            {pref.data && (
              <Button
                variant="ghost"
                onClick={() => {
                  set(setting(pref.data!));
                  setStep(2);
                  setStyle(-1);
                }}
              >
                استفاده از ترجیحات ذخیره‌شده
              </Button>
            )}
          </>
        ) : step === 1 ? (
          <>
            <h2>بیشتر چه استفاده‌ای از گوشی داری؟</h2>
            <p className="subtle">
              در مرحله بعد می‌تونی اهمیت ویژگی‌ها رو تغییر بدی.
            </p>
            <div className="choices">
              {presets.map((p, i) => (
                <button
                  key={i}
                  aria-pressed={style === i}
                  onClick={() => select(i)}
                >
                  <p.icon />
                  {p.label}
                </button>
              ))}
            </div>
          </>
        ) : (
          <>
            <h2>کدوم ویژگی‌ها مهم‌ترن؟</h2>
            <Priorities value={s} change={set} />
            <small>برند دلخواه تا ۱۰ امتیاز بیشتر می‌گیرد.</small>
          </>
        )}
        {!valid(s) && (
          <p role="alert">
            بازه قیمت باید معتبر و حداقل یک اولویت بیشتر از صفر باشد.
          </p>
        )}
        <div className="row mt-4">
          {step > 0 && (
            <Button variant="outline" onClick={() => setStep(step - 1)}>
              <ArrowRight />
              قبلی
            </Button>
          )}
          <Button
            size="lg"
            disabled={!valid(s)}
            onClick={() => setStep(step + 1)}
          >
            {step === 2 ? "نمایش پیشنهادها" : "مرحله بعد"}
            <ArrowLeft />
          </Button>
        </div>
      </motion.div>
    </div>
  );
}
function Matches({
  stretch,
  economical,
  value,
  edit,
  editBudget,
  adjustBudget,
  reset,
}: {
  value: Settings;
  edit: () => void;
  editBudget: () => void;
  adjustBudget: (
    budget: Partial<Pick<Settings, "min_price" | "max_price">>,
  ) => void;
  reset: () => void;
  stretch: boolean;
  economical: boolean;
}) {
  const [rank, setRank] = useState(economical ? "balanced" : "score");
  const session = useSession();
  const q = useInfiniteQuery({
    initialPageParam: 1,
    queryKey: [
      "private",
      "suggestions",
      session.data?.user?.id,
      rank,
      value,
      stretch,
    ],
    enabled: !!session.data,
    queryFn: ({ pageParam }) =>
      api<Results>(
        "api/recommendations/preview?available_only=1&include_specs=1&page_size=8&ranking=" +
          rank +
          "&page=" +
          pageParam +
          "&stretch=" +
          Number(stretch),
        "POST",
        value,
        session.data?.csrf,
      ),
    refetchInterval: (query) =>
      query.state.data?.pages[0]?.sync_running ? 30000 : false,
    getNextPageParam: (last, pages) =>
      last.next ? pages.length + 1 : undefined,
  });
  const hint = q.data?.pages[0].empty_hint;
  const syncing = q.data?.pages[0].sync_running;
  const specs = q.data?.pages[0].spec_suggestions;
  const floor = hint?.lowest_price;
  const noPrices = hint?.reason === "no_fresh_prices";
  const emptyCatalog = hint?.reason === "empty_catalog";
  return (
    <>
      <div className="between flex-wrap mb-5">
        <h1>پیشنهادهای شما</h1>
        <div className="row flex-wrap">
          <SaveSettings value={value} />
          {!!q.data?.pages[0].count && <SaveResults value={value} />}
          <Button variant="outline" onClick={edit}>
            تغییر اولویت‌ها
          </Button>
          <Button variant="ghost" onClick={reset}>
            شروع دوباره
          </Button>
        </div>
      </div>
      {q.data && <Picks results={q.data.pages[0]} cap={value.max_price} />}
      {session.data?.user && q.data && (
        <LearningPanel results={q.data.pages[0]} />
      )}
      <div className="between options-line">
        <p>
          {q.data
            ? num(q.data.pages[0].count) + " مدل با قیمت معتبر"
            : "در حال بررسی مدل‌ها"}
        </p>
        <select
          aria-label="ترتیب پیشنهادها"
          className="select"
          style={{ width: "auto" }}
          value={rank}
          onChange={(e) => setRank(e.target.value)}
        >
          <option value="score">امتیاز تطابق</option>
          <option value="balanced">تطابق و ارزش خرید</option>
          <option value="value">امتیاز به ازای قیمت</option>
          <option value="performance">عملکرد به ازای قیمت</option>
        </select>
      </div>
      {session.isError ? (
        <Retry retry={session.refetch} />
      ) : q.isPending ? (
        <Loading />
      ) : q.isError ? (
        <Retry retry={q.refetch} />
      ) : !q.data.pages[0].count ? (
        <>
          <Empty
            text={
              syncing
                ? "به‌روزرسانی قیمت‌ها ادامه دارد. هر ۳۰ ثانیه با همین بودجه دوباره بررسی می‌کنیم."
                : emptyCatalog
                  ? "هنوز گوشی‌ای در فهرست بازار ثبت نشده است."
                  : noPrices
                    ? "در ۲۴ ساعت گذشته برای هیچ گوشی قیمت معتبری تأیید نشده است. تغییر بودجه کمکی نمی‌کند."
                    : "در این بازه قیمت تأییدشده‌ای پیدا نشد."
            }
          >
            <Button disabled={q.isFetching} onClick={() => q.refetch()}>
              {q.isFetching ? "در حال بررسی…" : "بررسی دوباره"}
            </Button>
            {noPrices || emptyCatalog || syncing ? (
              <>
                {noPrices && (
                  <Link href="/market?available_only=0">
                    مشاهدهٔ مشخصات همهٔ مدل‌ها بدون تضمین قیمت روز
                  </Link>
                )}
              </>
            ) : (
              <>
                {floor != null &&
                value.max_price != null &&
                floor > value.max_price ? (
                  <>
                    <p>ارزان‌ترین گزینهٔ تأییدشده {num(floor)} تومان است.</p>
                    <Button onClick={() => adjustBudget({ max_price: floor })}>
                      افزایش سقف به {num(floor)} تومان
                    </Button>
                  </>
                ) : floor != null &&
                  value.min_price != null &&
                  floor < value.min_price ? (
                  <Button onClick={() => adjustBudget({ min_price: null })}>
                    نمایش گزینه‌های ارزان‌تر با حذف حداقل قیمت
                  </Button>
                ) : null}
                <Button variant="outline" onClick={editBudget}>
                  تغییر بودجه
                </Button>
              </>
            )}
          </Empty>
          {!!specs?.length && (
            <section aria-labelledby="spec-title" className="mt-6">
              <h2 id="spec-title">پیشنهاد بر اساس مشخصات</h2>
              <p className="subtle mb-4">
                این مدل‌ها با اولویت‌های شما همخوانی دارند. قیمت روز، موجودی و
                تناسب با بودجهٔ شما تأیید نشده است.
              </p>
              <div className="products">
                {specs.map(
                  ({ smartphone, recommendation_score, reasons, caveats }) => (
                    <Card
                      key={smartphone.id}
                      phone={{
                        ...smartphone,
                        latest_price: null,
                        source_url: null,
                        price_check: null,
                      }}
                      verified={false}
                      badge={num(recommendation_score) + " از ۱۰۰"}
                    >
                      <p className="reason">{fa(reasons[0])}</p>
                      <details className="breakdown">
                        <summary>چرا این گوشی؟</summary>
                        {[...reasons.slice(1), ...caveats].map((text) => (
                          <p key={text}>{fa(text)}</p>
                        ))}
                      </details>
                    </Card>
                  ),
                )}
              </div>
            </section>
          )}
        </>
      ) : (
        <>
          <div className="products">
            {q.data.pages
              .flatMap((r) => r.results)
              .map((m) => (
                <Card
                  key={m.smartphone.id}
                  phone={{ ...m.smartphone, latest_price: m.latest_price }}
                  badge={
                    num(
                      rank === "balanced"
                        ? m.balanced_score
                        : m.recommendation_score,
                    ) + " از ۱۰۰"
                  }
                >
                  <p className="reason">{fa(m.reasons[0])}</p>
                  <details className="breakdown">
                    <summary>چرا این گوشی؟</summary>
                    {m.reasons.slice(1).map((text) => (
                      <p key={text}>{fa(text)}</p>
                    ))}
                    <p>
                      تطابق {num(m.recommendation_score)} · ارزش خرید{" "}
                      {num(m.value_index)} از ۱۰۰
                    </p>
                    <p>
                      ارزش خرید ۵۰ نشان‌دهندهٔ میانهٔ کارایی نسبت به قیمت در این
                      بازه است.
                    </p>
                    <p>پوشش داده‌های امتیازدهی {num(m.coverage)}٪</p>
                    {m.caveats.map((text) => (
                      <p key={text}>{fa(text)}</p>
                    ))}
                    {Object.entries(m.breakdown).map(([k, v]) => (
                      <div key={k}>
                        <div className="between">
                          <span>
                            {weights[(k + "_weight") as keyof Weights]}
                          </span>
                          {num(v)}
                        </div>
                        <progress max="100" value={v} />
                      </div>
                    ))}
                  </details>
                  {q.data.pages[0].learning.enabled && <Vote match={m} />}
                </Card>
              ))}
          </div>
          {q.hasNextPage && !q.isFetchingNextPage && (
            <More onClick={() => q.fetchNextPage()} />
          )}
        </>
      )}
    </>
  );
}
