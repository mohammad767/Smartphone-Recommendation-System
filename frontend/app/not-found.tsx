import Link from "next/link";
export default function Missing() {
  return (
    <div className="empty">
      <h2>صفحه پیدا نشد</h2>
      <Link href="/market">بازار گوشی</Link>
    </div>
  );
}
