import { Suspense } from "react";
import { Login } from "@/components/account";
import Loading from "../loading";
export const metadata = {
  title: "ورود و ثبت‌نام",
  robots: { index: false, follow: false },
};
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <Login />
    </Suspense>
  );
}
