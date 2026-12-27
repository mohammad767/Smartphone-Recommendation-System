"use client";
import { useSearchParams, useRouter } from "next/navigation";
import { useState } from "react";
import { SlidersHorizontal, Search } from "lucide-react";
import { useBrands, usePhones, useSession } from "@/lib/api";
import { num, brandName } from "@/lib/types";
import { Grid, More, Loading, Retry, Empty } from "./cards";
import { Button } from "./ui/button";
export function Market() {
  const params = useSearchParams();
  return (
    <Catalog
      key={params.toString()}
      values={new URLSearchParams(params.toString())}
    />
  );
}
function Catalog({ values: original }: { values: URLSearchParams }) {
  const values = new URLSearchParams(original);
  const router = useRouter();
  const [invalid, setInvalid] = useState(false);
  const [filters, setFilters] = useState(false),
    [count, setCount] = useState(12);
  const verified = values.get("available_only") !== "0";
  const brands = useBrands();
  values.set("available_only", verified ? "1" : "0");
  const session = useSession();
  const personal = verified && !!session.data?.user;
  if (!personal && values.get("sort") === "personal") values.delete("sort");
  const sort = values.get("sort") || (values.get("q") ? "relevance" : "newest");
  const q = usePhones(
    values.toString(),
    sort === "personal" ? session.data?.user?.id : undefined,
  );
  const options = (key: string, label: string, items: number[]) => (
    <label>
      {label}
      <select name={key} defaultValue={values.get(key) || ""}>
        <option value="">همه</option>
        {items.map((i) => (
          <option key={i} value={i}>
            {num(i)}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <>
      <div className="page-title">
        <h1>بازار گوشی</h1>
        <p className="muted">جست‌وجو در مدل‌ها و قیمت نسخه‌های مختلف</p>
      </div>
      <div className="market">
        <Button
          className="toggle-filters"
          variant="outline"
          aria-expanded={filters}
          onClick={() => setFilters(!filters)}
        >
          <SlidersHorizontal />
          فیلترهای جست‌وجو
        </Button>
        <form
          className={"fields panel " + (filters ? "expanded" : "")}
          onSubmit={(e) => {
            e.preventDefault();
            const p = new URLSearchParams();
            new FormData(e.currentTarget).forEach((value, k) => {
              if (String(value).trim()) p.set(k, String(value).trim());
            });
            if (
              p.has("max_price") &&
              Number(p.get("min_price")) > Number(p.get("max_price"))
            ) {
              setInvalid(true);
              return;
            }
            setInvalid(false);
            setFilters(false);
            if (p.get("available_only") === "0" && p.get("sort") === "personal")
              p.delete("sort");
            router.push("/market?" + p);
          }}
        >
          <div className="between">
            <h2>
              <SlidersHorizontal size={19} />
              فیلترها
            </h2>
            <button
              type="button"
              className="text-accent text-sm"
              onClick={(e) => {
                setInvalid(false);
                e.currentTarget.form?.reset();
                router.push("/market");
              }}
            >
              حذف همه
            </button>
          </div>
          <label>
            جست‌وجو
            <input
              name="q"
              maxLength={90}
              defaultValue={values.get("q") || ""}
              placeholder="مدل یا تراشه"
            />
            <small className="subtle">
              مثلاً «آیفون ۱۷ پرو ۲۵۶ گیگ» یا «گیمینگ تا ۸۰ میلیون»
            </small>
          </label>
          <label>
            برند
            <select
              key={brands.data?.length}
              name="brand"
              defaultValue={values.get("brand")?.toLowerCase() || ""}
            >
              <option value="">تمام برندها</option>
              {brands.data?.map((b) => (
                <option key={b.id} value={b.name.toLowerCase()}>
                  {brandName(b.name)}
                </option>
              ))}
            </select>
          </label>
          <label>
            حداقل قیمت (تومان)
            <input
              name="min_price"
              type="number"
              min={0}
              defaultValue={values.get("min_price") || ""}
              placeholder="از"
            />
          </label>
          <label>
            حداکثر قیمت (تومان)
            <input
              name="max_price"
              type="number"
              min={1}
              defaultValue={values.get("max_price") || ""}
              placeholder="تا"
            />
          </label>
          <div className="split">
            {options("min_ram", "حداقل رم", [4, 6, 8, 12, 16, 24])}
            {options("min_storage", "حداقل حافظه", [64, 128, 256, 512, 1024])}
          </div>
          {options(
            "min_battery",
            "حداقل باتری (میلی‌آمپرساعت)",
            [4000, 5000, 5500, 6000, 7000],
          )}
          {options(
            "min_refresh",
            "حداقل نرخ نوسازی (هرتز)",
            [60, 90, 120, 144],
          )}
          <label>
            وضعیت قیمت
            <select name="available_only" defaultValue={verified ? "1" : "0"}>
              <option value="1">با قیمت تأییدشده</option>
              <option value="0">همه، بر اساس نسخه اصلی</option>
            </select>
          </label>
          <input type="hidden" name="sort" value={values.get("sort") || ""} />
          {invalid && (
            <p role="alert">
              حداقل قیمت باید کمتر از حداکثر قیمت یا برابر با آن باشد.
            </p>
          )}
          <Button>
            <Search />
            اعمال فیلترها
          </Button>
        </form>
        <div>
          <div className="between options-line">
            <b>{q.data ? num(q.data.length) + " گوشی" : "نتیجه جست‌وجو"}</b>
            <select
              aria-label="مرتب‌سازی"
              className="select"
              value={sort}
              onChange={(e) => {
                values.set("sort", e.target.value);
                router.push("/market?" + values);
              }}
            >
              <option value="relevance">مرتبط‌ترین</option>
              {personal && <option value="personal">مطابق سلیقهٔ من</option>}
              <option value="newest">جدیدترین</option>
              <option value="price">ارزان‌ترین</option>
              <option value="-price">گران‌ترین</option>
              <option value="performance">عملکرد بهتر</option>
              <option value="battery">باتری بهتر</option>
            </select>
          </div>
          {sort === "personal" && (
            <p className="subtle">
              ابتدا مدل و کاربرد درخواستی، سپس امتیاز تطابق با ترجیحات حساب شما.
              فیلترهای قیمت همین صفحه اعمال می‌شوند.
            </p>
          )}
          {!verified && (
            <p className="muted">
              قیمت‌های نسخه اصلی ممکن است قدیمی یا نمونه باشند. قیمت‌های معتبر
              را در جزئیات هر گوشی ببینید.
            </p>
          )}
          {q.isPending ? (
            <Loading />
          ) : q.isError ? (
            <Retry retry={q.refetch} />
          ) : !q.data.length ? (
            <Empty>
              <Button onClick={() => router.push("/market?available_only=0")}>
                همه مدل‌ها
              </Button>
            </Empty>
          ) : (
            <Grid items={q.data.slice(0, count)} verified={verified} />
          )}
          {(q.data?.length || 0) > count && (
            <More onClick={() => setCount(count + 12)} />
          )}
        </div>
      </div>
    </>
  );
}
