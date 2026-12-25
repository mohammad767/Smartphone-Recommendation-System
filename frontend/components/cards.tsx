"use client";
import { useState } from "react";
import Link from "next/link";
import {
  GitCompareArrows,
  Heart,
  SearchX,
  RefreshCcw,
  ArrowLeft,
} from "lucide-react";
import { useFavorites } from "@/lib/api";
import { useCompare } from "@/lib/compare";
import { Phone, phoneLink, num, memory, nameOf, brandName } from "@/lib/types";
import images from "@/lib/images.json";
import { Button } from "./ui/button";

export function Photo({ p, large = false }: { p: Phone; large?: boolean }) {
  const [loaded, setLoaded] = useState("");
  const key =
    p.zoomit_slug ||
    (p.brand.name + " " + p.name).toLowerCase().replace(/[^a-z0-9]+/g, "-");
  const url = p.image_url || (images as Record<string, string>)[key];
  const sheet = /iphone 17 pro/i.test(p.name)
    ? 0
    : /galaxy s25 ultra/i.test(p.name)
      ? 1
      : /xiaomi (15|17) ultra/i.test(p.name)
        ? 2
        : /galaxy a56/i.test(p.name)
          ? 3
          : -1;
  const original = url && loaded === url;
  const hue = (p.id * 57) % 360;
  return (
    <div className={"product-photo" + (large ? " big" : "")}>
      {url && (
        <img
          src={url}
          loading={large ? "eager" : "lazy"}
          onLoad={() => setLoaded(url)}
          onError={() => setLoaded("")}
          style={{ opacity: original ? 1 : 0 }}
          aria-hidden={!original}
          referrerPolicy="no-referrer"
          alt={p.name}
        />
      )}
      {!original &&
        (sheet >= 0 ? (
          <div
            role="img"
            aria-label={"تصویر نمایشی " + p.name}
            className="packshot"
            style={{
              backgroundPosition:
                (sheet % 2 ? "right" : "left") +
                " " +
                (sheet >= 2 ? "bottom" : "top"),
            }}
          />
        ) : (
          <div
            className="mock"
            role="img"
            aria-label="طرح نمایشی گوشی"
            style={{ "--h": hue } as React.CSSProperties}
          >
            <div className="rear">
              <i />
              <i />
              <i />
            </div>
            <div className="screen" />
          </div>
        ))}
      {large && !original && <small>تصویر نمایشی</small>}
    </div>
  );
}
export function Price({ price }: { price: number | null }) {
  return price ? (
    <span className="price">
      {num(price)} <small>تومان</small>
    </span>
  ) : (
    <small>قیمت نامشخص</small>
  );
}
export function Actions({ id }: { id: number }) {
  const { ids, toggle } = useCompare(),
    fav = useFavorites();
  return (
    <div className="card-actions">
      <button
        className="fav"
        title="علاقه‌مندی"
        aria-label="علاقه‌مندی"
        aria-pressed={fav.saved(id)}
        onClick={() => fav.toggle(id)}
      >
        <Heart fill={fav.saved(id) ? "currentColor" : "none"} />
      </button>
      <button
        title="مقایسه"
        aria-label="مقایسه"
        aria-pressed={ids.includes(id)}
        onClick={() => toggle(id)}
      >
        <GitCompareArrows />
      </button>
    </div>
  );
}
export function Card({
  phone: p,
  verified = true,
  badge,
  children,
}: {
  phone: Phone;
  verified?: boolean;
  badge?: string;
  children?: React.ReactNode;
}) {
  return (
    <article className="product">
      <Actions id={p.id} />
      <Link href={phoneLink(p)} className="product-link">
        <Photo p={p} />
        <div className="between mini">
          <span>{brandName(p.brand.name)}</span>
          {badge && <b>{badge}</b>}
        </div>
        <h3 dir="auto">{nameOf(p)}</h3>
        <span className="subtle">{memory(p)}</span>
        <div className="between product-foot">
          <Price price={verified ? p.latest_price : null} />
          <ArrowLeft size={18} />
        </div>
      </Link>
      {children}
    </article>
  );
}
export function Grid({
  items,
  verified = true,
}: {
  items: Phone[];
  verified?: boolean;
}) {
  return items.length ? (
    <div className="products">
      {items.map((p) => (
        <Card
          key={p.id}
          phone={p}
          verified={verified}
          badge={
            p.similarity !== undefined
              ? num(p.similarity) + "٪ شباهت"
              : undefined
          }
        />
      ))}
    </div>
  ) : (
    <Empty />
  );
}
export function Empty({
  text = "گوشی‌ای با این مشخصات پیدا نشد.",
  children,
}: {
  text?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="empty">
      <SearchX />
      <p>{text}</p>
      {children}
    </div>
  );
}
export function Loading() {
  return (
    <div className="products" role="status" aria-label="در حال بارگذاری">
      {[1, 2, 3, 4].map((i) => (
        <div key={i} className="skeleton" />
      ))}
    </div>
  );
}
export function Retry({ retry }: { retry: () => void }) {
  return (
    <div className="empty">
      <p>دریافت اطلاعات ناموفق بود.</p>
      <Button variant="outline" onClick={retry}>
        <RefreshCcw />
        تلاش دوباره
      </Button>
    </div>
  );
}
export function More({ onClick }: { onClick: () => void }) {
  return (
    <div className="center">
      <Button variant="outline" onClick={onClick}>
        نمایش بیشتر
      </Button>
    </div>
  );
}
