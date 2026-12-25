import { Suspense } from "react";
import { Favorites } from "@/components/account";
import Loading from "../loading";
export const metadata = {
  title: "علاقه‌مندی‌ها",
  robots: { index: false, follow: false },
};
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <Favorites />
    </Suspense>
  );
}
