"use client";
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
            const value = Number(new FormData(e.currentTarget).get("target"));
            setBusy(true);
            try {
              await api(
                "api/alerts/" + id,
                "PUT",
                { target_price: value },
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
          <Button disabled={busy}>{active ? "ویرایش هدف" : "ثبت هشدار"}</Button>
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
  const [v, setV] = useState(original);
  const similar = useQuery({
    queryKey: ["similar", p.id],
    queryFn: () =>
      data<Phone[]>(
        "api/smartphones/" + p.id + "/similar?limit=4&available_only=1",
      ),
  });
  const specs = [
    ["تراشه", p.chipset.name],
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
          <Photo p={p} large />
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
                  setV(item);
                  window.history.replaceState(null, "", url(item));
                }}
              >
                {memory(item)}
              </button>
            ))}
          </div>
          {v?.offers.length ? (
            v.offers.map((o) => (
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
            ))
          ) : (
            <p className="muted">
              این نسخه قیمت تأییدشده ندارد. نسخه‌های دیگر را بررسی کنید.
            </p>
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
            {specs.map(([k, a]) => (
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
            <Watch id={v.id} link={url(v)} />
          </div>
        )}
      </div>
      <div className="section-head">
        <h2>گوشی‌های مشابه</h2>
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
