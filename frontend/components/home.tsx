"use client";
import { BudgetPicks } from "./buying";
import { useState } from "react";
import Link from "next/link";
import { motion } from "motion/react";
import {
  WandSparkles,
  ArrowLeft,
  ChevronLeft,
  Camera,
  BatteryCharging,
  Cpu,
  Sparkles,
  ChartNoAxesCombined,
  BellRing,
  GitCompareArrows,
  Flame,
} from "lucide-react";
import { Grid, Retry, Loading } from "./cards";
import { Button } from "./ui/button";
import { usePhones } from "@/lib/api";
import { brandName } from "@/lib/types";
const brands = [
  "Apple",
  "Samsung",
  "Xiaomi",
  "Google",
  "Honor",
  "Oneplus",
  "Motorola",
  "Oppo",
];
const features = [
  {
    title: "مقایسهٔ دقیق",
    copy: "تا چهار گوشی را کنار هم بررسی کن.",
    href: "/compare",
    icon: GitCompareArrows,
  },
  {
    title: "نمودار قیمت",
    copy: "تغییرات قیمت هر نسخه را ببین.",
    href: "/market",
    icon: ChartNoAxesCombined,
  },
  {
    title: "هشدار کاهش قیمت",
    copy: "با رسیدن به قیمت دلخواهت باخبر شو.",
    href: "/alerts",
    icon: BellRing,
  },
];
export function Home() {
  const query = usePhones(),
    all = usePhones("available_only=0");
  const [tab, setTab] = useState(0);
  const available = query.data || [];
  const fallback = query.isSuccess && !available.length;
  const phones = fallback ? all.data || [] : available;
  const top = [
    "iPhone 17 Pro",
    "Galaxy S25 Ultra",
    "Xiaomi 17 Ultra",
    "Samsung Galaxy A56",
  ];
  const priority = (name: string) =>
    top.includes(name) ? top.indexOf(name) : 10;
  const sorted = [...phones].sort((a, b) =>
    tab === 0
      ? priority(a.name) - priority(b.name)
      : tab === 1
        ? (a.latest_price || 0) - (b.latest_price || 0)
        : tab === 2
          ? b.battery_mah - a.battery_mah
          : (b.release_date || "").localeCompare(a.release_date || ""),
  );
  return (
    <>
      <section className="hero">
        <div className="hero-info">
          <div className="eyebrow">
            <Sparkles size={17} /> دستیار هوشمند خرید گوشی
          </div>
          <h1>
            گوشی بعدیت رو
            <br />
            <span>هوشمندانه انتخاب کن</span>
          </h1>
          <p>
            بودجه و اولویت‌هات رو بگو تا از بین مدل‌های موجود، مناسب‌ترین
            گوشی‌ها رو برات پیدا کنیم.
          </p>
          <div className="flex flex-wrap gap-3">
            <Button size="lg" asChild>
              <Link href="/recommend">
                <WandSparkles />
                شروع پیشنهاد هوشمند
                <ArrowLeft />
              </Link>
            </Button>
            <Button asChild size="lg" variant="outline">
              <Link href="/market">مشاهده بازار گوشی</Link>
            </Button>
          </div>
        </div>
        <motion.div
          className="hero-visual"
          initial={{ opacity: 0.6, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.55 }}
        >
          <div className="orbit" />
          <img
            src="/hero.png"
            alt="دو گوشی هوشمند با نمایشگر فیروزه‌ای و بدنه نقره‌ای"
            fetchPriority="high"
          />
          <span className="float-icon fi1">
            <Camera />
          </span>
          <span className="float-icon fi2">
            <Cpu />
          </span>
          <span className="float-icon fi3">
            <BatteryCharging />
          </span>
        </motion.div>
      </section>
      <div className="brands">
        {brands.map((b) => (
          <Link
            key={b}
            href={
              "/market?brand=" +
              b +
              (available.some(
                (p) => p.brand.name.toLowerCase() === b.toLowerCase(),
              )
                ? ""
                : "&available_only=0")
            }
          >
            <span
              style={{ maskImage: "url(/" + b + ".svg)" }}
              className={"symbol " + b}
            />
            <span>{brandName(b)}</span>
          </Link>
        ))}
      </div>
      <section className="section">
        <div className="section-head">
          <h2>
            <Flame />
            منتخب گوشی‌ها
          </h2>
          <div className="tabs">
            {["پیشنهاد ما", "اقتصادی", "باتری قوی", "جدیدترین"].map((x, i) => (
              <button
                disabled={fallback && i === 1}
                key={x}
                aria-pressed={tab === i}
                onClick={() => setTab(i)}
              >
                {x}
              </button>
            ))}
          </div>
          <Link href="/market" className="view-all">
            مشاهده همه <ChevronLeft size={18} />
          </Link>
        </div>
        {fallback && (
          <p className="muted">
            قیمت تأییدشده‌ای در ۲۴ ساعت اخیر نداریم. مدل‌های کاتالوگ را ببینید.
          </p>
        )}
        {query.isLoading || (fallback && all.isLoading) ? (
          <Loading />
        ) : query.isError || (fallback && all.isError) ? (
          <Retry
            retry={() => {
              query.refetch();
              all.refetch();
            }}
          />
        ) : (
          <Grid items={sorted.slice(0, 4)} verified={!fallback} />
        )}
      </section>
      <BudgetPicks />
      <div className="feature-grid">
        {features.map((f) => (
          <Link href={f.href} className="feature" key={f.title}>
            <f.icon />
            <div>
              <h3>{f.title}</h3>
              <small>{f.copy}</small>
            </div>
            <ChevronLeft />
          </Link>
        ))}
      </div>
    </>
  );
}
