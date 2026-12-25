import { cache } from "react";
import { notFound } from "next/navigation";
import { backend } from "@/lib/server";
import { Product } from "@/components/detail";
import type { Detail } from "@/lib/types";
type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ ram?: string; storage?: string }>;
};
const lookup = cache(async (id: string): Promise<Detail> => {
  if (!/^\d{1,15}$/.test(id)) notFound();
  const res = await fetch(backend() + "/api/smartphones/" + id + "/", {
    cache: "no-store",
    signal: AbortSignal.timeout(10000),
  });
  if (res.status === 404) notFound();
  if (!res.ok) throw Error("Phone lookup unavailable");
  return (await res.json()).data;
});
export async function generateMetadata({ params }: Props) {
  const phone = await lookup((await params).id);
  return {
    title: "قیمت و مشخصات " + phone.name,
    description:
      "مشخصات، نمودار قیمت و مقایسه نسخه‌های " +
      phone.name +
      " با تراشه " +
      phone.chipset.name,
  };
}
export default async function Page({ params, searchParams }: Props) {
  const p = await lookup((await params).id),
    q = await searchParams;
  const chosen =
    p.variants.find(
      (v) => v.ram_gb === Number(q.ram) && v.storage_gb === Number(q.storage),
    ) ||
    p.variants.find((v) => v.offers.length) ||
    p.variants[0];
  return <Product key={p.id + "-" + chosen?.id} p={p} original={chosen} />;
}
