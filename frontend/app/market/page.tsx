import { Suspense } from "react";
import { Market } from "@/components/market";
import Loading from "../loading";
export const metadata = { title: "بازار گوشی" };
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <Market />
    </Suspense>
  );
}
