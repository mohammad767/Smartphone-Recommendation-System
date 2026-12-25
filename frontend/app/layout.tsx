import type { Metadata } from "next";
import "@fontsource-variable/vazirmatn";
import "./globals.css";
import { Shell } from "@/components/shell";
export const metadata: Metadata = {
  title: {
    default: "گوشی‌یار | انتخاب هوشمند گوشی",
    template: "%s | گوشی‌یار",
  },
  description:
    "گوشی‌ها را مقایسه کنید، قیمت نسخه‌های مختلف را ببینید و بر اساس بودجه و اولویت‌های خود پیشنهاد بگیرید.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fa" dir="rtl" suppressHydrationWarning>
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
