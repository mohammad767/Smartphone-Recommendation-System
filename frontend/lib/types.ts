export type Brand = { id: number; name: string };
export type Offer = {
  source: string;
  source_url: string;
  checked_at: string;
  price: number;
};
export type Variant = {
  id: number;
  ram_gb: number;
  storage_gb: number;
  offers: Offer[];
};
export type Phone = {
  id: number;
  name: string;
  brand: Brand;
  zoomit_slug: string | null;
  image_url?: string | null;
  latest_price: number | null;
  source_url: string | null;
  price_check: { checked_at: string; source: string; status: string } | null;
  chipset: {
    name: string;
    geekbench_single: number | null;
    geekbench_multi: number | null;
    benchmark_url: string;
  };
  performance_estimated: boolean;
  ram_gb: number;
  storage_gb: number;
  storage_type: string;
  battery_mah: number;
  fast_charging_w: number | null;
  display_type: string;
  display_refresh_hz: number;
  display_ppi: number;
  main_camera_mp: number;
  release_date: string;
  similarity?: number;
  camera_score?: number;
  performance_score?: number;
  battery_score?: number;
  display_score?: number;
};
export type Detail = Phone & {
  variants: Variant[];
  details?: {
    photos?: string[];
    os?: string;
    weight?: string;
    screen_size?: string;
    resolution?: string;
    gpu?: string;
    selfie?: string;
    wireless_charging?: string;
    port?: string;
  };
};
export type History = { source: string; observed_at: string; price: number };
export type User = {
  id: number;
  phone: string | null;
  full_name: string | null;
  email: string | null;
  birth_date: string | null;
  is_staff: boolean;
};
export type Session = { csrf: string; user: User | null };
export type Alert = {
  email_enabled: boolean;
  phone: string;
  variant_id: number;
  ram_gb: number;
  storage_gb: number;
  target_price: number;
  notification: null | {
    email_status:
      | "off"
      | "pending"
      | "sending"
      | "sent"
      | "failed"
      | "uncertain"
      | "cancelled";
    price: number;
    source: string;
    sent_at: string;
    source_url: string;
    read: boolean;
  };
};
export type Weights = {
  camera_weight: number;
  performance_weight: number;
  battery_weight: number;
  display_weight: number;
};
export type Preferences = Weights & {
  min_price: number | null;
  max_price: number | null;
  preferred_brand: Brand | null;
};
export type Match = {
  smartphone: Phone;
  latest_price: number;
  source_url: string;
  recommendation_score: number;
  breakdown: Record<string, number>;
  value_score: number;
  value_index: number;
  balanced_score: number;
  reasons: string[];
  caveats: string[];
  coverage: number;
  feedback: number;
};
export type Results = {
  sync_running?: boolean;
  spec_suggestions?: (Pick<
    Match,
    "recommendation_score" | "reasons" | "caveats"
  > & {
    smartphone: Omit<Phone, "price_check" | "latest_price" | "source_url">;
  })[];
  empty_hint?: {
    reason: "budget" | "no_fresh_prices" | "empty_catalog";
    lowest_price: number | null;
  };
  learning: {
    enabled: boolean;
    base: Record<string, number>;
    preferences: number;
    interactions: number;
    session_models: number;
    searches: number;
    votes: number;
    favorites: number;
  };
  picks: Partial<Record<"best" | "preferred" | "cheaper" | "stretch", Match>>;
  weights: Record<string, number>;
  count: number;
  next: string | null;
  results: Match[];
};
export const num = (n: number) =>
  n.toLocaleString("fa-IR", { maximumFractionDigits: 2 });
export const date = (s: string) =>
  new Date(s).toLocaleDateString("fa-IR", {
    timeZone: "Asia/Tehran",
    year: "numeric",
    month: "short",
    day: "numeric",
  });
export const memory = (p: Pick<Phone, "ram_gb" | "storage_gb">) =>
  num(p.storage_gb) + " گیگابایت  •  رم " + num(p.ram_gb);
export const nameOf = (p: Phone) =>
  p.name.replace(/^(Apple|Samsung|Xiaomi) /i, "");
export const source = (s: string) =>
  ({
    zoomit: "زومیت",
    torob: "ترب",
    digikala: "دیجی‌کالا",
    technolife: "تکنولایف",
    z_digikala: "دیجی‌کالا",
    z_technolife: "تکنولایف",
    z_bartardigital: "برتر دیجیتال",
    z_unitech: "یونی‌تک",
    z_pishromobile: "پیشرو موبایل",
    z_moboasia: "موبوآسیا",
    z_avaneed: "آوانید",
    z_yasertebat: "یاس ارتباط",
    "z_gooshi-online": "گوشی آنلاین",
    z_gooshishop: "گوشی‌شاپ",
    z_mobit: "مبیت",
    z_farnaa: "فرنا",
    z_tchmarket: "تی‌سی‌اچ مارکت",
    z_isatisplus: "ایساتیس پلاس",
    z_kalabala: "کالا بالا",
    z_ttaria: "تی‌تی آریا",
  })[s] || s;
export const phoneLink = (p: Phone) =>
  "/phones/" + p.id + "?ram=" + p.ram_gb + "&storage=" + p.storage_gb;
export const weights = {
  performance_weight: "عملکرد",
  camera_weight: "دوربین",
  battery_weight: "باتری",
  display_weight: "نمایشگر",
};
export const defaults: Weights = {
  camera_weight: 50,
  battery_weight: 50,
  display_weight: 50,
  performance_weight: 50,
};
export const brandName = (s: string) =>
  ({
    apple: "اپل",
    samsung: "سامسونگ",
    xiaomi: "شیائومی",
    google: "گوگل",
    honor: "آنر",
    oneplus: "وان‌پلاس",
    oppo: "اوپو",
    motorola: "موتورولا",
    realme: "ریلمی",
    nokia: "نوکیا",
  })[s.toLowerCase()] || s;
