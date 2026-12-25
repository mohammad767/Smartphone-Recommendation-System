import { Suspense } from "react";
import { Account } from "@/components/account";
import Loading from "../loading";
export const metadata = {
  title: "حساب کاربری",
  robots: { index: false, follow: false },
};
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <Account />
    </Suspense>
  );
}
