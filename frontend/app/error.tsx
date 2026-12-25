"use client";
export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <div className="empty">
      <h2>نمایش صفحه ممکن نشد</h2>
      <button className="btn primary" onClick={reset}>
        تلاش مجدد
      </button>
    </div>
  );
}
