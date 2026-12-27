"use client";
import { useObservation } from "./behavior";
import { PriceAdvice } from "./buying";
import { useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import {
  BatteryCharging,
  Bell,
  Camera,
  Cpu,
  Monitor,
  ExternalLink,
  ChevronLeft,
  ListChecks,
} from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, data, report, useAlerts, useSession } from "@/lib/api";
import {
  num,
  memory,
  Detail,
  Variant,
  Phone,
  source,
  date,
  brandName,
} from "@/lib/types";
import { Photo, Actions, Price, Grid, Retry, Loading } from "./cards";
import { Button } from "./ui/button";
const HistoryChart = dynamic(() => import("./history"), {
  ssr: false,
  loading: () => <div className="skeleton" />,
});
function Watch({ id, link }: { id: number; link: string }) {
  const { data: s } = useSession(),
    client = useQueryClient(),
    alerts = useAlerts();
  const [busy, setBusy] = useState(false);
  const active = alerts.data?.find((a) => a.variant_id === id);
  return (
    <section className="alert-form fields">
      <h3 className="row">
        <Bell size={19} />
        هشدار کاهش قیمت
      </h3>
      {s?.user ? (
        <form
          className="fields"
          onSubmit={async (e) => {
            e.preventDefault();
            const fields = new FormData(e.currentTarget);
            const value = Number(fields.get("target"));
            setBusy(true);
            try {
              await api(
                "api/alerts/" + id,
                "PUT",
                { target_price: value, email_enabled: fields.has("email") },
                s.csrf,
              );
              await client.invalidateQueries({
                queryKey: ["private", "alerts"],
              });
              toast.success("هشدار ذخیره شد");
            } catch (e) {
              report(e);
            } finally {
              setBusy(false);
            }
          }}
        >
          <label>
            قیمت هدف به تومان
            <input
              type="number"
              name="target"
              min={1}
              max={1e15}
              required
              placeholder="قیمت دلخواه"
              key={active?.target_price}
              defaultValue={active?.target_price}
            />
          </label>
          {s.user.email && !s.user.phone && (
            <label className="check">
              <input
                key={String(active?.email_enabled)}
                type="checkbox"
                name="email"
                defaultChecked={active?.email_enabled}
              />{" "}
              ارسال به ایمیل ورود
            </label>
          )}
          <Button disabled={busy || alerts.isLoading}>
            {active ? "ویرایش هدف" : "ثبت هشدار"}
          </Button>
          <small>
            اولین بررسی موفق در قیمت هدف یا کمتر، یک اعلان داخل حساب ایجاد
            می‌کند.
          </small>
        </form>
      ) : (
        <Link
          className="text-accent"
          href={"/login?next=" + encodeURIComponent(link)}
        >
          برای ثبت هشدار وارد شوید ←
        </Link>
      )}
    </section>
  );
}
export function Product({ p, original }: { p: Detail; original?: Variant }) {
  useObservation("view", [p.id]);
  const [v, setV] = useState(original);
  const [photo, setPhoto] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const photos = p.details?.photos || [];
  const attrs = p.details;

  const unavailable = !v?.offers.length;
  const [cap, setCap] = useState<number | null>(null);
  const alternate = p.variants
    .filter((x) => x.offers.length)
    .sort((a, b) => a.offers[0].price - b.offers[0].price)[0];
  const similar = useQuery({
    queryKey: ["similar", p.id, cap],
    queryFn: () =>
      data<Phone[]>(
        "api/smartphones/" +
          p.id +
          "/similar?limit=4&available_only=1" +
          (cap ? "&max_price=" + cap : ""),
      ),
  });
  const specs = [
    ["تراشه", p.chipset.name],
    ["پردازنده گرافیکی", attrs?.gpu],
    ["سیستم‌عامل هنگام عرضه", attrs?.os],
    ["وزن", attrs?.weight],
    ["اندازه نمایشگر", attrs?.screen_size],
    ["وضوح تصویر", attrs?.resolution],
    ["دوربین سلفی", attrs?.selfie],
    ["شارژ بی‌سیم", attrs?.wireless_charging],
    ["درگاه اتصال", attrs?.port],
    ["فناوری حافظه", p.storage_type?.toUpperCase().replace("_", ".")],
    ["نمایشگر", p.display_type?.replaceAll("_", " ")],
    ["تراکم پیکسل", p.display_ppi + " ppi"],
    ["شارژ سریع", p.fast_charging_w ? num(p.fast_charging_w) + " وات" : null],
    ["Geekbench تک‌هسته‌ای", p.chipset.geekbench_single],
    ["Geekbench چند‌هسته‌ای", p.chipset.geekbench_multi],
    ["تاریخ عرضه", p.release_date ? date(p.release_date) : null],
  ];
  const url = (variant: Variant) =>
    "/phones/" +
    p.id +
    "?ram=" +
    variant.ram_gb +
    "&storage=" +
    variant.storage_gb;
  return (
    <>
      <div className="breadcrumb">
        <Link href="/">خانه</Link>
        <ChevronLeft size={15} />
        <Link href="/market">بازار گوشی</Link>
        <ChevronLeft size={15} />
        <span dir="auto">{p.name}</span>
      </div>
      <article className="panel detail">
        <div className="photo-wrap">
          <Photo p={{ ...p, image_url: photos[photo] || p.image_url }} large />
          {photos.length > 1 && (
            <div
              className="variants justify-center"
              role="group"
              aria-label="عکس‌های محصول"
            >
              {photos.map((url, i) => (
                <button
                  type="button"
                  key={url}
                  aria-label={"تصویر " + num(i + 1)}
                  aria-pressed={i === photo}
                  onClick={() => setPhoto(i)}
                >
                  {num(i + 1)}
                </button>
              ))}
            </div>
          )}
          <Actions id={p.id} />
        </div>
        <div>
          <Link
            href={
              "/market?available_only=0&brand=" +
              encodeURIComponent(p.brand.name)
            }
            className="text-accent"
          >
            {brandName(p.brand.name)}
          </Link>
          <h1 dir="auto">{p.name}</h1>
          <div className="fact-grid">
            <div>
              <Camera />
              <small>دوربین</small>
              {num(p.main_camera_mp)} MP
            </div>
            <div>
              <BatteryCharging />
              <small>باتری</small>
              {num(p.battery_mah)} mAh
            </div>
            <div>
              <Cpu />
              <small>رم</small>
              {num(v?.ram_gb || p.ram_gb)} GB
            </div>
            <div>
              <Monitor />
              <small>نمایشگر</small>
              {num(p.display_refresh_hz)} Hz
            </div>
          </div>
          <h3>انتخاب نسخه</h3>
          <div className="variants">
            {p.variants.map((item) => (
              <button
                key={item.id}
                aria-pressed={item.id === v?.id}
                onClick={() => {
                  setExpanded(false);
                  setV(item);
                  window.history.replaceState(null, "", url(item));
                }}
              >
                {memory(item)}
              </button>
            ))}
          </div>
          {v?.offers.length ? (
            <>
              {v.offers.some((o) => o.source.startsWith("z_")) && (
                <small>
                  پیشنهاد فروشگاه‌ها از طریق زومیت دریافت شده است. پیش از خرید،
                  موجودی و رجیستری را در فروشگاه بررسی کنید.
                </small>
              )}
              {v.offers.slice(0, expanded ? undefined : 3).map((o) => (
                <div key={o.source} className="between offer">
                  <Price price={o.price} />
                  <small>{date(o.checked_at)}</small>
                  {o.source_url.startsWith("https://") && (
                    <a
                      href={o.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      مشاهده در {source(o.source)} <ExternalLink size={16} />
                    </a>
                  )}
                </div>
              ))}
              {v.offers.length > 3 && (
                <Button variant="ghost" onClick={() => setExpanded(!expanded)}>
                  {expanded
                    ? "نمایش کمتر"
                    : "مشاهدهٔ هر " + num(v.offers.length) + " پیشنهاد"}
                </Button>
              )}
            </>
          ) : (
            <div className="stack">
              <p className="muted">این نسخه قیمت تأییدشده ندارد.</p>
              {alternate && (
                <Button
                  variant="outline"
                  onClick={() => {
                    setV(alternate);
                    setExpanded(false);
                    window.history.replaceState(null, "", url(alternate));
                  }}
                >
                  {memory(alternate)} · {num(alternate.offers[0].price)} تومان
                </Button>
              )}
              <Link className="text-accent" href="#alternatives">
                دیدن جایگزین‌های موجود
              </Link>
            </div>
          )}
        </div>
      </article>
      <div className="details-grid">
        <div className="panel">
          <h2>
            <ListChecks />
            مشخصات فنی
          </h2>
          <dl>
            {specs
              .filter(([, a]) => a !== undefined)
              .map(([k, a]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd dir="auto">{a || "—"}</dd>
                </div>
              ))}
          </dl>
          {p.chipset.benchmark_url && (
            <a
              className="text-accent"
              target="_blank"
              rel="noopener noreferrer"
              href={p.chipset.benchmark_url}
            >
              منبع بنچمارک
            </a>
          )}
        </div>
        {v && (
          <div className="panel stack" key={v.id}>
            <HistoryChart id={v.id} />
            <PriceAdvice id={v.id} />
            <Watch id={v.id} link={url(v)} />
          </div>
        )}
      </div>
      <div className="section-head">
        <h2 id="alternatives">
          {unavailable ? "جایگزین‌های موجود" : "گوشی‌های مشابه"}
        </h2>
        <form
          className="row flex-wrap"
          onSubmit={(event) => {
            event.preventDefault();
            setCap(
              Number(new FormData(event.currentTarget).get("cap")) || null,
            );
          }}
        >
          <input
            type="number"
            className="input"
            min={1}
            max={1e15}
            name="cap"
            aria-label="سقف بودجهٔ جایگزین‌ها"
            placeholder="حداکثر قیمت به تومان"
          />
          <Button variant="outline">اعمال سقف قیمت</Button>
        </form>
      </div>
      {similar.isLoading ? (
        <Loading />
      ) : similar.isError ? (
        <Retry retry={similar.refetch} />
      ) : (
        <Grid items={similar.data || []} />
      )}
    </>
  );
}
