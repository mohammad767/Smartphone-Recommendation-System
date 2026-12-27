"use client";
import { BehaviorSettings } from "./behavior";
import { SavedResults } from "./insights";
import { useEffect, useState, type ReactNode } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  Bell,
  Check,
  Heart,
  UserRound,
  LogOut,
  Trash2,
  Pencil,
  Settings2,
  Smartphone,
  Mail,
} from "lucide-react";
import Link from "next/link";
import {
  api,
  report,
  Failure,
  type Captcha,
  useSession,
  useAlerts,
  useFavorites,
  usePhones,
} from "@/lib/api";
import {
  num,
  memory,
  source,
  date,
  type Session,
  type User,
  type Alert,
} from "@/lib/types";
import { Button } from "./ui/button";
import { Empty, Grid, Price, Retry, Loading } from "./cards";
import {
  Budget,
  Priorities,
  SaveSettings,
  setting,
  initial,
  usePreferences,
  type Settings,
} from "./wizard";

function sessionLink(path: string | null) {
  if (
    !path ||
    !/^\/(account|alerts|favorites|recommend|market|phones\/\d+)(\?[^#]*)?$/.test(
      path,
    )
  )
    return "/account";
  return path;
}
export function Login() {
  const { data: s, isPending, isError, refetch } = useSession(),
    client = useQueryClient(),
    router = useRouter();
  const next = sessionLink(useSearchParams().get("next"));
  const [ticket, setTicket] = useState(""),
    [busy, setBusy] = useState(false),
    [destination, setDestination] = useState(""),
    [email, setEmail] = useState(false),
    [message, setMsg] = useState(""),
    [sentAt, setSentAt] = useState(0),
    [now, setNow] = useState(0);
  const [challenge, setChallenge] = useState<
    (Captcha & { sending: boolean }) | null
  >(null);
  const [answer, setAnswer] = useState("");
  const [delay, setDelay] = useState(30);
  const [blockedUntil, setBlockedUntil] = useState(0);
  const blocked = Math.max(0, Math.ceil((blockedUntil - now) / 1000));
  function proof(sending: boolean) {
    return challenge?.sending === sending && answer.length === 5
      ? { captcha_id: challenge.captcha_id, captcha_answer: answer }
      : {};
  }
  function handleError(error: unknown, sending: boolean) {
    const failure = error instanceof Failure ? error : null;
    setChallenge(failure?.challenge ? { ...failure.challenge, sending } : null);
    setAnswer("");
    if (failure?.retry) {
      setNow(Date.now());
      if (sending && ticket)
        setDelay(Math.ceil((Date.now() - sentAt) / 1000) + failure.retry);
      else setBlockedUntil(Date.now() + failure.retry * 1000);
      setMsg("");
    } else {
      setMsg(
        failure?.status === 400 && !sending
          ? "کد نامعتبر یا منقضی شده است."
          : (failure?.message ?? "خطا در ارتباط با سرور"),
      );
    }
  }
  useEffect(() => {
    if (!ticket && !blocked) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [ticket, blocked]);
  const elapsed = Math.floor((now - sentAt) / 1000);
  const resendWait = Math.max(0, delay - elapsed);
  const expired = !!ticket && elapsed >= 120;
  async function sendCode(val: string) {
    const { temp_token } = await api<{ temp_token: string }>(
      "auth/request-otp",
      "POST",
      { ...(email ? { email: val } : { phone: val }), ...proof(true) },
      s?.csrf,
      (headers) => setDelay(Number(headers.get("x-otp-resend-after")) || 30),
    );
    const started = Date.now();
    setChallenge(null);
    setAnswer("");
    setSentAt(started);
    setNow(started);
    setTicket(temp_token);
    setDestination(val);
  }
  async function resend() {
    setBusy(true);
    setMsg("");
    try {
      await sendCode(destination);
      toast.success("کد تازه ارسال شد. آخرین کد دریافتی را وارد کن.");
    } catch (error) {
      handleError(error, true);
    } finally {
      setBusy(false);
    }
  }
  if (isPending) return <Loading />;
  if (isError) return <Retry retry={refetch} />;
  if (s?.user)
    return (
      <Empty text="وارد حساب شده‌اید.">
        <Button asChild>
          <Link href={next}>ادامه</Link>
        </Button>
      </Empty>
    );
  return (
    <div className="panel fields login">
      <div className="intro">
        <span className="stamp">{email ? <Mail /> : <Smartphone />}</span>
        <h1>
          {ticket
            ? email
              ? "تأیید ایمیل"
              : "تأیید شماره موبایل"
            : "ورود و ثبت‌نام"}
        </h1>
        <p className="muted">
          {ticket
            ? "کد شش‌رقمی ارسال‌شده به " +
              destination +
              " را وارد کن. کد دو دقیقه اعتبار دارد."
            : "برای ذخیره گوشی‌ها و دریافت هشدار قیمت وارد شو."}
        </p>
      </div>
      {!ticket && (
        <div className="choices channels" role="group" aria-label="روش ورود">
          <button
            disabled={busy}
            aria-pressed={!email}
            onClick={() => {
              setChallenge(null);
              setAnswer("");
              setEmail(false);
              setMsg("");
            }}
          >
            <Smartphone size={17} />
            موبایل
          </button>
          <button
            disabled={busy}
            aria-pressed={email}
            onClick={() => {
              setChallenge(null);
              setAnswer("");
              setEmail(true);
              setMsg("");
            }}
          >
            <Mail size={17} />
            ایمیل
          </button>
        </div>
      )}
      <form
        key={String(email) + ticket}
        className="fields"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setMsg("");
          const raw = String(new FormData(e.currentTarget).get("input")).trim();
          const val =
            email && !ticket
              ? raw
              : raw
                  .replace(/[۰-۹]/g, (c) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(c)))
                  .replace(/[٠-٩]/g, (c) => String("٠١٢٣٤٥٦٧٨٩".indexOf(c)));
          try {
            if (!ticket) {
              if (!email && !/^(09\d{9}|\+989\d{9})$/.test(val)) {
                setMsg("شماره موبایل معتبر وارد کن.");
                return;
              }
              await sendCode(val);
            } else {
              const result = await api<Session>(
                "auth/session",
                "POST",
                { temp_token: ticket, otp: val, ...proof(false) },
                s?.csrf,
              );
              client.removeQueries({ queryKey: ["private"] });
              client.setQueryData(["session"], result);
              router.replace(next);
              toast.success("وارد حساب شدید.");
            }
          } catch (e) {
            handleError(e, !ticket);
          } finally {
            setBusy(false);
          }
        }}
      >
        <label>
          {ticket ? "کد ورود" : email ? "آدرس ایمیل" : "شماره موبایل"}
          <input
            name="input"
            autoFocus={!!ticket}
            disabled={expired}
            inputMode={ticket ? "numeric" : email ? "email" : "tel"}
            defaultValue={
              !ticket && email === destination.includes("@") ? destination : ""
            }
            type={!ticket && email ? "email" : "tel"}
            dir="ltr"
            autoComplete={ticket ? "one-time-code" : email ? "email" : "tel"}
            required
            maxLength={ticket ? 6 : email ? 254 : 13}
            minLength={ticket ? 6 : email ? 3 : 11}
            placeholder={
              ticket ? "______" : email ? "you@example.com" : "09123456789"
            }
          />
        </label>
        {challenge && (
          <label>
            {challenge.sending && ticket
              ? "عدد تصویر برای ارسال مجدد"
              : "عدد تصویر امنیتی"}
            <img
              width="192"
              height="64"
              src={"data:image/png;base64," + challenge.captcha_image}
              alt="تصویر امنیتی پنج‌رقمی"
            />
            <input
              dir="ltr"
              inputMode="numeric"
              autoComplete="off"
              maxLength={5}
              value={answer}
              onChange={(e) =>
                setAnswer(
                  e.target.value
                    .replace(/[۰-۹]/g, (c) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(c)))
                    .replace(/[٠-٩]/g, (c) => String("٠١٢٣٤٥٦٧٨٩".indexOf(c)))
                    .replace(/[^0-9]/g, ""),
                )
              }
            />
          </label>
        )}
        {blocked > 0 && (
          <p role="alert">تلاش دوباره تا {num(blocked)} ثانیهٔ دیگر</p>
        )}
        {message && <p role="alert">{message}</p>}
        {ticket && (
          <div className="otp-note">
            <span>
              {expired
                ? "اعتبار کد تمام شد. یک کد تازه بگیر."
                : "زمان باقی‌مانده " + num(120 - elapsed) + " ثانیه"}
            </span>
            {email && (
              <small>اگر ایمیل را نمی‌بینی، پوشهٔ هرزنامه را هم بررسی کن.</small>
            )}
          </div>
        )}
        <Button disabled={busy || expired || blocked > 0}>
          {busy ? "لطفاً صبر کنید…" : ticket ? "تأیید و ورود" : "دریافت کد ورود"}
        </Button>
        {ticket && (
          <Button
            type="button"
            variant="outline"
            disabled={busy || resendWait > 0 || blocked > 0}
            onClick={resend}
          >
            {resendWait > 0
              ? "ارسال مجدد تا " + num(resendWait) + " ثانیهٔ دیگر"
              : "ارسال مجدد کد"}
          </Button>
        )}
        {ticket && (
          <Button
            disabled={busy}
            type="button"
            variant="ghost"
            onClick={() => {
              setTicket("");
              setChallenge(null);
              setAnswer("");
              setMsg("");
            }}
          >
            {email
              ? "تغییر ایمیل یا روش ورود"
              : "تغییر روش ورود یا دریافت مجدد کد"}
          </Button>
        )}
      </form>
    </div>
  );
}
function Private({ children, title }: { children: ReactNode; title: string }) {
  const path = usePathname();
  const { data: s, isError, refetch, isPending } = useSession();
  if (isPending) return <Loading />;
  if (isError) return <Retry retry={refetch} />;
  if (!s?.user)
    return (
      <Empty text={"برای دیدن " + title + " وارد حسابت شو."}>
        <Button asChild>
          <Link href={"/login?next=" + path}>ورود / ثبت‌نام</Link>
        </Button>
      </Empty>
    );
  return (
    <>
      <div className="between flex-wrap mb-6">
        <h1>{title}</h1>
        <nav className="tabs">
          {[
            ["/account", "حساب من"],
            ["/favorites", "علاقه‌مندی‌ها"],
            ["/alerts", "هشدارها"],
          ].map(([href, text]) => (
            <Link
              aria-current={path === href ? "page" : undefined}
              key={href}
              href={href}
            >
              {text}
            </Link>
          ))}
        </nav>
      </div>
      {children}
    </>
  );
}
function Profile({ user }: { user: User }) {
  const client = useQueryClient(),
    { data: s } = useSession(),
    router = useRouter();
  const [busy, setBusy] = useState(false);
  return (
    <section className="panel fields">
      <h2>
        <UserRound />
        اطلاعات شخصی
      </h2>
      <form
        className="fields"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          const values = Object.fromEntries(new FormData(e.currentTarget));
          try {
            await api(
              "auth/profile",
              "PATCH",
              {
                ...values,
                ...(user.phone ? { email: values.email || null } : {}),
                birth_date: values.birth_date || null,
              },
              s?.csrf,
            );
            await client.invalidateQueries({ queryKey: ["session"] });
            toast.success("تغییرات ذخیره شد");
          } catch (e) {
            report(e);
          } finally {
            setBusy(false);
          }
        }}
      >
        {user.phone && (
          <label>
            شماره موبایل
            <input readOnly value={user.phone} dir="ltr" />
          </label>
        )}
        <label>
          نام و نام خانوادگی
          <input
            name="full_name"
            maxLength={100}
            defaultValue={user.full_name || ""}
          />
        </label>
        <label>
          {user.phone ? "ایمیل تماس (برای ورود نیست)" : "ایمیل ورود"}
          <input
            readOnly={!user.phone}
            type="email"
            name={user.phone ? "email" : undefined}
            dir="ltr"
            defaultValue={user.email || ""}
          />
        </label>
        <label>
          تاریخ تولد (میلادی)
          <input
            type="date"
            name="birth_date"
            defaultValue={user.birth_date || ""}
            max={new Date().toISOString().slice(0, 10)}
          />
        </label>
        <Button disabled={busy}>ذخیره تغییرات</Button>
      </form>
      <Button
        variant="danger"
        onClick={async () => {
          try {
            const result = await api<Session>(
              "auth/session",
              "DELETE",
              undefined,
              s?.csrf,
            );
            client.setQueryData(["session"], result);
            client.removeQueries({ queryKey: ["private"] });
            router.replace("/");
          } catch (e) {
            report(e);
          }
        }}
      >
        <LogOut />
        خروج از حساب
      </Button>
    </section>
  );
}
function PreferencesForm({ saved }: { saved: Settings }) {
  const [value, set] = useState(saved);
  return (
    <section className="panel fields">
      <h2>
        <Settings2 />
        ترجیحات خرید
      </h2>
      <Budget value={value} change={set} />
      <Priorities value={value} change={set} />
      <SaveSettings value={value} />
      <Link href="/recommend" className="text-accent">
        رفتن به پیشنهاد هوشمند ←
      </Link>
    </section>
  );
}
export function Account() {
  const { data: s } = useSession(),
    pref = usePreferences();
  return (
    <Private title="حساب کاربری">
      <div className="account-grid">
        {s?.user && <Profile user={s.user} />}
        {pref.isLoading ? (
          <Loading />
        ) : pref.isError ? (
          <Retry retry={pref.refetch} />
        ) : (
          <PreferencesForm saved={pref.data ? setting(pref.data) : initial} />
        )}
      </div>
      <BehaviorSettings />
      <SavedResults />
    </Private>
  );
}
export function Favorites() {
  const { query } = useFavorites(),
    phones = usePhones();
  return (
    <Private title="علاقه‌مندی‌ها">
      {query.isLoading || phones.isLoading ? (
        <Loading />
      ) : query.isError || phones.isError ? (
        <Retry
          retry={() => {
            query.refetch();
            phones.refetch();
          }}
        />
      ) : !query.data?.length ? (
        <Empty text="هنوز گوشی‌ای ذخیره نکرده‌اید.">
          <Link className="row" href="/market">
            <Heart />
            انتخاب گوشی
          </Link>
        </Empty>
      ) : (
        <Grid
          items={query.data.map(
            (p) =>
              phones.data?.find((x) => p.id === x.id) || {
                ...p,
                latest_price: null,
              },
          )}
        />
      )}
    </Private>
  );
}
function AlertItem({ alert: a }: { alert: Alert }) {
  const [edit, setEdit] = useState(false),
    [busy, setBusy] = useState(false);
  const { data: s } = useSession(),
    client = useQueryClient();
  const n = a.notification;
  async function update(method: string, target?: number, email?: boolean) {
    setBusy(true);
    try {
      await api(
        "api/alerts/" + a.variant_id,
        method,
        target ? { target_price: target, email_enabled: email } : undefined,
        s?.csrf,
      );
      await client.invalidateQueries({ queryKey: ["private", "alerts"] });
      setEdit(false);
      toast.success(method === "DELETE" ? "هشدار حذف شد" : "هشدار به‌روز شد");
    } catch (e) {
      report(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <article className="panel stack">
      <div className="between flex-wrap">
        <h3 dir="auto">{a.phone}</h3>
        <span className="pill">
          {n ? (n.read ? "خوانده شده" : "اعلان جدید") : "در انتظار قیمت هدف"}
        </span>
      </div>
      <small>{memory(a)}</small>
      {a.email_enabled && (
        <small>
          هشدار ایمیلی ·{" "}
          {n
            ? {
                off: "برای هشدار بعدی",
                pending: "در صف ارسال",
                sending: "در حال ارسال",
                sent: "تحویل به سرویس ایمیل",
                failed: "ارسال ناموفق",
                uncertain: "وضعیت ارسال نامشخص",
                cancelled: "لغو شد",
              }[n.email_status]
            : "فعال"}
        </small>
      )}
      <div className="between">
        هدف شما <Price price={a.target_price} />
      </div>
      {n && (
        <div className="offer between">
          <span>
            {source(n.source)} · {date(n.sent_at)}
          </span>
          <Price price={n.price} />
          {n.source_url.startsWith("https://") && (
            <a target="_blank" rel="noopener noreferrer" href={n.source_url}>
              مشاهده منبع
            </a>
          )}
        </div>
      )}
      {edit && (
        <form
          className="fields"
          onSubmit={(e) => {
            e.preventDefault();
            const fields = new FormData(e.currentTarget);
            update("PUT", Number(fields.get("target")), fields.has("email"));
          }}
        >
          <label>
            هدف جدید به تومان
            <input
              name="target"
              type="number"
              min={1}
              required
              defaultValue={a.target_price}
            />
          </label>
          {s?.user?.email && !s.user.phone && (
            <label className="check">
              <input
                type="checkbox"
                name="email"
                defaultChecked={a.email_enabled}
              />{" "}
              ارسال به ایمیل ورود
            </label>
          )}
          <Button disabled={busy}>ذخیره</Button>
        </form>
      )}
      <div className="row flex-wrap">
        {n && !n.read && (
          <Button size="sm" disabled={busy} onClick={() => update("PATCH")}>
            <Check />
            خواندم
          </Button>
        )}
        <Button
          size="sm"
          variant="outline"
          disabled={busy}
          onClick={() => setEdit(!edit)}
        >
          <Pencil />
          {edit ? "بستن" : "ویرایش"}
        </Button>
        <Button
          size="sm"
          variant="danger"
          disabled={busy}
          onClick={() => update("DELETE")}
        >
          <Trash2 />
          حذف
        </Button>
      </div>
    </article>
  );
}
export function Alerts() {
  const { data: list, isLoading, isError, refetch } = useAlerts();
  return (
    <Private title="هشدارهای قیمت">
      {isLoading ? (
        <Loading />
      ) : isError ? (
        <Retry retry={refetch} />
      ) : !list?.length ? (
        <Empty text="در صفحهٔ هر گوشی، نسخه و قیمت هدف را مشخص کنید.">
          <Link href="/market" className="row">
            <Bell />
            انتخاب از بازار
          </Link>
        </Empty>
      ) : (
        <div className="account-grid">
          {list.map((a) => (
            <AlertItem key={a.variant_id} alert={a} />
          ))}
        </div>
      )}
    </Private>
  );
}
