import { Suspense } from "react";
import { Alerts } from "@/components/account";
import Loading from "../loading";
export const metadata = {
  title: "هشدارهای قیمت",
  robots: { index: false, follow: false },
};
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <Alerts />
    </Suspense>
  );
}
