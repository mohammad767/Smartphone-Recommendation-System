"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider, useTheme } from "next-themes";
import { Toaster } from "sonner";
import {
  Search,
  Sun,
  Moon,
  Heart,
  UserRound,
  Menu,
  X,
  GitCompareArrows,
  Bell,
  ArrowLeft,
} from "lucide-react";
import { MotionConfig } from "motion/react";
import { Button } from "./ui/button";
import { useCompare } from "@/lib/compare";
import { useSession, useAlerts } from "@/lib/api";
import { num } from "@/lib/types";

export function Logo() {
  return (
    <Link className="logo" href="/">
      <img src="/mark.svg" width="38" height="38" alt="" />
      گوشی<span>یار</span>
    </Link>
  );
}
const nav = [
  ["/", "خانه"],
  ["/market", "بازار گوشی"],
  ["/recommend", "پیشنهاد هوشمند"],
  ["/compare", "مقایسه"],
];
function Navigation() {
  const path = usePathname(),
    router = useRouter(),
    { resolvedTheme, setTheme } = useTheme();
  const [menu, setMenu] = useState(false),
    [search, setSearch] = useState(false);
  const { data: s } = useSession(),
    { data: alerts } = useAlerts();
  const { ids, clear } = useCompare();
  useEffect(() => {
    void useCompare.persist.rehydrate();
  }, []);
  useEffect(() => {
    setMenu(false);
    setSearch(false);
  }, [path]);
  return (
    <>
      <header className="top">
        <div className="wrap header-inner">
          <Button
            size="icon"
            variant="ghost"
            className="mobile-toggle"
            aria-label="فهرست"
            aria-expanded={menu}
            onClick={() => setMenu(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </Button>
          <Logo />
          <nav className={menu ? "links show" : "links"}>
            {nav.map(([url, label]) => (
              <Link
                className={path === url ? "active" : ""}
                key={url}
                onClick={() => setMenu(false)}
                href={url}
              >
                {label}
                {url === "/compare" && ids.length > 0 && (
                  <b className="count">{num(ids.length)}</b>
                )}
              </Link>
            ))}
          </nav>
          <div className="head-tools">
            <form
              role="search"
              className={search ? "search open" : "search"}
              onSubmit={(e) => {
                e.preventDefault();
                const q = String(
                  new FormData(e.currentTarget).get("q") || "",
                ).trim();
                router.push("/market?q=" + encodeURIComponent(q));
                setSearch(false);
                e.currentTarget.reset();
              }}
            >
              <button type="submit" aria-label="جست‌وجو">
                <Search />
              </button>
              <input
                id="quick-search"
                name="q"
                maxLength={90}
                aria-label="جست‌وجوی گوشی"
                placeholder="جست‌وجوی گوشی..."
              />
            </form>
            <Button
              variant="ghost"
              size="icon"
              className="search-mobile"
              aria-label="باز کردن جست‌وجو"
              onClick={() => {
                setSearch(!search);
                setTimeout(
                  () => document.getElementById("quick-search")?.focus(),
                  50,
                );
              }}
            >
              {search ? <X /> : <Search />}
            </Button>
            <Button
              variant="ghost"
              size="icon"
              aria-label="تغییر پوسته"
              onClick={() =>
                setTheme(resolvedTheme === "dark" ? "light" : "dark")
              }
            >
              <Moon className="moon" />
              <Sun className="sun" />
            </Button>
            <Button variant="ghost" size="icon" asChild>
              <Link aria-label="علاقه‌مندی‌ها" href="/favorites">
                <Heart />
              </Link>
            </Button>
            {s?.user && (
              <Button asChild size="icon" variant="ghost">
                <Link href="/alerts" aria-label="هشدارها" className="relative">
                  <Bell />
                  {alerts?.some(
                    (a) => a.notification && !a.notification.read,
                  ) && <i className="dot" />}
                </Link>
              </Button>
            )}
            <Button asChild variant="outline" className="login-btn">
              <Link
                href={s?.user ? "/account" : "/login"}
                aria-label={s?.user ? "حساب کاربری" : "ورود و ثبت‌نام"}
              >
                <UserRound />
                <span>{s?.user ? "حساب من" : "ورود / ثبت‌نام"}</span>
              </Link>
            </Button>
          </div>
        </div>
      </header>
      {!!ids.length && path !== "/compare" && (
        <div className="compare-bar">
          <GitCompareArrows />
          <span>{num(ids.length)} از ۴ گوشی</span>
          <Link href="/compare">
            مشاهدهٔ مقایسه <ArrowLeft size={16} />
          </Link>
          <button aria-label="پاک کردن مقایسه" onClick={clear}>
            <X size={18} />
          </button>
        </div>
      )}
    </>
  );
}
export function Shell({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { retry: 1, staleTime: 45000, refetchOnWindowFocus: true },
        },
      }),
  );
  return (
    <ThemeProvider attribute="class" defaultTheme="light">
      <QueryClientProvider client={client}>
        <MotionConfig reducedMotion="user">
          <Navigation />
          <main className="wrap">{children}</main>
          <footer>
            <div className="wrap between">
              <Logo />
              <small>
                قیمت‌ها به تومان است. پیش از خرید، موجودی فروشگاه را بررسی کنید.
              </small>
              <Link href="/compare">مقایسه گوشی‌ها</Link>
              <Link href="/alerts">هشدار قیمت</Link>
            </div>
          </footer>
          <Toaster dir="rtl" position="bottom-left" richColors />
        </MotionConfig>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
