import { test, expect, Page } from "@playwright/test";
import { readFileSync } from "node:fs";
const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });
async function fits(page: Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
}
test.beforeEach(async ({ page }) => {
  await page.route("https://api2.zoomit.ir/**", (route) => route.abort());
  page.on("pageerror", (error) => {
    throw error;
  });
});
test("market, version and price history", async ({ page }) => {
  await page.goto("/market");
  await page.getByPlaceholder("مدل یا تراشه").fill("آیفون ۱۷ پرو ۱۰۲۴ گیگ");
  await button(page, "اعمال فیلترها").click();
  await expect(page.locator(".product-link").first()).toHaveAttribute(
    "href",
    /storage=1024/,
  );
  await page.getByPlaceholder("مدل یا تراشه").fill("iPhone");
  await button(page, "اعمال فیلترها").click();
  await expect(page).toHaveURL(/q=iPhone/);
  await page.locator(".product-link").first().click();
  await expect(page.locator("h1")).toHaveText("iPhone 17 Pro");
  await expect(page.getByText("تصویر نمایشی", { exact: true })).toBeVisible();
  await expect(page.locator(".chart svg").first()).toBeVisible();
  const gallery = page.getByRole("group", { name: "عکس‌های محصول" });
  const image = page.locator(".detail .product-photo img");
  const original = await image.getAttribute("src");
  await gallery.getByRole("button").nth(1).click();
  await expect(image).not.toHaveAttribute("src", original!);
  await expect(page.getByText("سیستم‌عامل هنگام عرضه")).toBeVisible();
  await expect(page.locator(".detail .offer")).toContainText("۱۰۰٬۰۰۰٬۰۰۰");
  await page
    .locator(".variants:not([role]) [aria-pressed=false]")
    .first()
    .click();
  await expect(page).toHaveURL(/storage=1024/);
  await expect(page.locator(".detail .offer")).toContainText("۱۳۰٬۰۰۰٬۰۰۰");
  await page.reload();
  await expect(page.locator(".detail .offer")).toContainText("۱۳۰٬۰۰۰٬۰۰۰");
});
test("mobile recommendation, theme and persisted comparison", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  await expect(page.locator(".product").first()).toBeVisible();
  await fits(page);
  await button(page, "تغییر پوسته").click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.getByText("شروع پیشنهاد هوشمند").click();
  await button(page, "مرحله بعد").click();
  await button(page, "عکاسی").click();
  await button(page, "مرحله بعد").click();
  await button(page, "نمایش پیشنهادها").click();
  await expect(page.locator(".product h3").first()).toHaveText("iPhone 17 Pro");
  await fits(page);
  await page.locator(".product [aria-label=مقایسه]").first().click();
  await page.locator(".compare-bar a").click();
  const select = page.getByLabel("افزودن گوشی");
  await expect(select.locator("option")).toHaveCount(5);
  await select.selectOption({ index: 1 });
  await expect(page.locator("thead th")).toHaveCount(3);
  await page.reload();
  await expect(page.locator("thead th")).toHaveCount(3);
  await expect(page.getByText("مزیت و ضعف با اولویت شما")).toBeVisible();
  await expect(page.locator(".comparison")).toContainText("۱۰۰٬۰۰۰٬۰۰۰");
  await page.getByLabel("فقط تفاوت‌ها").check();
  await fits(page);
});
test("OTP session, profile, preferences, favorite, alert and logout", async ({
  page,
}) => {
  test.skip(
    !process.env.TEST_INBOX,
    "Requires isolated Django live_server fixture",
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/login");
  await page.getByLabel("شماره موبایل").fill("۰۹۱۲۲۱۱۱۱۱۱");
  await button(page, "دریافت کد ورود").click();
  const otp = page.getByPlaceholder("______");
  await expect(otp).toBeVisible();
  await otp.fill(readFileSync(process.env.TEST_INBOX!, "utf8"));
  await button(page, "تأیید و ورود").click();
  await page.getByLabel("نام و نام خانوادگی").fill("کاربر آزمایشی");
  await button(page, "ذخیره تغییرات").click();
  await expect(page.getByText("تغییرات ذخیره شد")).toBeVisible();
  await page.getByLabel("حداکثر قیمت (تومان)").fill("150000000");
  await button(page, "ذخیره ترجیحات").click();
  await expect(page.getByText("ترجیحات شما ذخیره شد")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("نام و نام خانوادگی")).toHaveValue(
    "کاربر آزمایشی",
  );
  await expect(page.getByLabel("حداکثر قیمت (تومان)")).toHaveValue("150000000");
  await fits(page);
  await page.goto("/market");
  await page.getByLabel("مرتب‌سازی").selectOption("personal");
  await expect(page).toHaveURL(/sort=personal/);
  await expect(page.getByText(/امتیاز تطابق با ترجیحات حساب/)).toBeVisible();
  await page.locator(".product-link").first().click();
  const heart = page.locator(".detail .fav");
  await heart.click();
  await expect(heart).toHaveAttribute("aria-pressed", "true");
  await page.getByPlaceholder("قیمت دلخواه").fill("95000000");
  await button(page, "ثبت هشدار").click();
  await expect(button(page, "ویرایش هدف")).toBeVisible();
  await fits(page);
  await page.goto("/alerts");
  await expect(page.locator("article")).toContainText("۹۵٬۰۰۰٬۰۰۰");
  await button(page, "حذف").click();
  await expect(page.locator("article")).toHaveCount(0);
  await page.goto("/favorites");
  await expect(page.locator(".product h3")).toHaveText("iPhone 17 Pro");
  await page.locator(".fav").click();
  await expect(page.locator(".product")).toHaveCount(0);
  await page.goto("/account");
  await button(page, "خروج از حساب").click();
  await expect(page).toHaveURL("/");
  await page.goto("/account");
  await expect(page.locator(".empty")).toBeVisible();
});

test("gateway limits routes, methods and session changes", async ({
  request,
}) => {
  expect((await request.get("/gateway/admin")).status()).toBe(404);
  expect((await request.delete("/gateway/api/smartphones/1")).status()).toBe(
    405,
  );
  expect(
    (
      await request.delete("/gateway/auth/session", {
        headers: { "Content-Type": "application/json" },
      })
    ).status(),
  ).toBe(403);
});

test("email registration, saved results, feedback and repeat login", async ({
  page,
}) => {
  test.setTimeout(60000);
  test.skip(
    !process.env.TEST_MAILBOX,
    "Requires isolated Django email fixture",
  );
  await page.setViewportSize({ width: 375, height: 812 });
  async function login() {
    await page.goto("/login");
    await button(page, "ایمیل").click();
    await page.getByLabel("آدرس ایمیل").fill("Customer@Example.org");
    await button(page, "دریافت کد ورود").click();
    await expect(page.getByPlaceholder("______")).toBeVisible();
    await page
      .getByPlaceholder("______")
      .fill(readFileSync(process.env.TEST_MAILBOX!, "utf8"));
    await button(page, "تأیید و ورود").click();
    await expect(page.getByLabel("ایمیل ورود")).toHaveValue(
      "customer@example.org",
    );
    await fits(page);
  }
  await login();
  await button(page, "فعال کردن ثبت رفتار").click();
  await expect(button(page, "توقف و حذف سابقه")).toBeVisible();
  const consent = page.getByLabel("مشارکت در پیشنهادهای گروهی");
  await expect(consent).not.toBeChecked();
  await consent.click();
  await expect(consent).toBeChecked();
  await page.goto("/market");
  const observed = page.waitForResponse(
    (r) =>
      r.url().endsWith("/recommendations/behavior") &&
      r.request().method() === "POST",
  );
  await page.locator(".product-link").first().click();
  expect((await observed).status()).toBe(204);
  await page.goto("/account");
  await expect(page.getByText(/۱ تعامل ثبت‌شده/)).toBeVisible();
  await expect(consent).toBeChecked();
  page.once("dialog", (dialog) => dialog.accept());
  await button(page, "توقف و حذف سابقه").click();
  await expect(page.getByText(/۰ تعامل ثبت‌شده/)).toBeVisible();
  await page.goto("/recommend");
  await button(page, "مرحله بعد").click();
  await button(page, "اقتصادی").click();
  await button(page, "مرحله بعد").click();
  await button(page, "نمایش پیشنهادها").click();
  await page.getByText("چرا این گوشی؟").first().click();
  await expect(page.getByText(/پوشش داده/).first()).toBeVisible();
  await button(page, "مناسب من").first().click();
  await expect(button(page, "مناسب من").first()).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page.getByText("پیشنهادها چطور شخصی شدند؟").click();
  await expect(page.getByText(/۱ رأی/)).toBeVisible();
  await fits(page);
  await button(page, "فقط انتخاب فعلی").click();
  await expect(button(page, "مناسب من")).toHaveCount(0);
  await button(page, "فعال کردن شخصی‌سازی").click();
  await expect(button(page, "مناسب من").first()).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await button(page, "ذخیره بهترین تطابق‌ها").click();
  await expect(page.getByText(/تا پنج مدل با بالاترین تطابق/)).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByText("پیشنهادها چطور شخصی شدند؟").click();
  await button(page, "پاک کردن اثر سابقه").click();
  await expect(button(page, "مناسب من").first()).toHaveAttribute(
    "aria-pressed",
    "false",
  );
  await fits(page);
  await page.goto("/account");
  await button(page, "خروج از حساب").click();
  await expect(page).toHaveURL("/");
  await login();
  await expect(page.locator(".rec-history")).toContainText("iPhone 17 Pro");
  page.once("dialog", (dialog) => dialog.accept());
  await button(page, "پاک کردن تاریخچه").click();
  await expect(page.locator(".rec-history")).toHaveCount(0);
  await page.goto("/market");
  await page.locator(".product-link").first().click();
  const emailAlert = page.getByLabel("ارسال به ایمیل ورود");
  await expect(emailAlert).not.toBeChecked();
  await emailAlert.check();
  await page.getByPlaceholder("قیمت دلخواه").fill("95000000");
  await button(page, "ثبت هشدار").click();
  await expect(button(page, "ویرایش هدف")).toBeVisible();
  await page.goto("/alerts");
  await expect(page.getByText(/هشدار ایمیلی/)).toBeVisible();
  await button(page, "ویرایش").click();
  await page.getByLabel("ارسال به ایمیل ورود").uncheck();
  await button(page, "ذخیره").click();
  await expect(page.getByText(/هشدار ایمیلی/)).toHaveCount(0);
});

test("email expiration and resend timer", async ({ page }) => {
  await page.clock.install();
  let requests = 0;
  await page.route("**/gateway/auth/request-otp", async (route) => {
    requests += 1;
    await route.fulfill({ json: { temp_token: "fixture-" + requests } });
  });
  await page.goto("/login");
  await button(page, "ایمیل").click();
  await page.getByLabel("آدرس ایمیل").fill("demo@example.org");
  await button(page, "دریافت کد ورود").click();
  const resend = page.getByRole("button", { name: /ارسال مجدد/ });
  await expect(resend).toBeDisabled();
  await page.clock.fastForward(31000);
  await expect(resend).toBeEnabled();
  await page.clock.fastForward(90000);
  await expect(button(page, "تأیید و ورود")).toBeDisabled();
  await expect(page.getByText(/اعتبار کد تمام شد/)).toBeVisible();
  await resend.click();
  await expect(button(page, "تأیید و ورود")).toBeEnabled();
  await expect(resend).toBeDisabled();
  expect(requests).toEqual(2);
});

test("captcha, localized digits and server retry countdown", async ({
  page,
}) => {
  await page.clock.install();
  let requests = 0;
  await page.route("**/gateway/auth/request-otp", async (route) => {
    requests++;
    if (requests === 1) {
      await route.fulfill({
        status: 403,
        json: {
          detail: "captcha_required",
          captcha_id: "challenge",
          captcha_image:
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
        },
      });
    } else {
      expect(route.request().postDataJSON()).toEqual({
        email: "demo@example.org",
        captcha_id: "challenge",
        captcha_answer: "12345",
      });
      await route.fulfill({
        status: 429,
        headers: { "Retry-After": "60" },
        json: {},
      });
    }
  });
  await page.goto("/login");
  await button(page, "ایمیل").click();
  await page.getByLabel("آدرس ایمیل").fill("demo@example.org");
  const submit = button(page, "دریافت کد ورود");
  await submit.click();
  await page.getByLabel(/عدد تصویر امنیتی/).fill("۱۲۳۴۵");
  await submit.click();
  await expect(submit).toBeDisabled();
  await expect(
    page.getByRole("alert").filter({ hasText: "تلاش دوباره" }),
  ).toBeVisible();
  await page.clock.fastForward(61000);
  await expect(submit).toBeEnabled();
  expect(requests).toEqual(2);
});

test("everyday first budget distinguishes unavailable prices and keeps priorities", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/recommend");
  await button(page, "تا ۶۰ میلیون").click();
  await button(page, "مرحله بعد").click();
  await button(page, "استفاده روزمره").click();
  await button(page, "مرحله بعد").click();
  await button(page, "نمایش پیشنهادها").click();
  // Only the 100M fixture has a verified offer. Don't change the budget silently.
  await expect(page.getByText(/ارزان‌ترین گزینهٔ تأییدشده/)).toBeVisible();
  const specs = page.getByRole("region", { name: "پیشنهاد بر اساس مشخصات" });
  await expect(specs.locator(".product")).toHaveCount(4);
  await expect(specs.getByText("قیمت نامشخص")).toHaveCount(4);
  await expect(specs).not.toContainText("iPhone 17 Pro");
  await expect(specs.locator(".price")).toHaveCount(0);
  await fits(page);
  await button(page, "تغییر بودجه").click();
  await expect(button(page, "تا ۶۰ میلیون")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await button(page, "مرحله بعد").click();
  await expect(button(page, "استفاده روزمره")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await button(page, "مرحله بعد").click();
  await button(page, "نمایش پیشنهادها").click();
  await page.getByRole("button", { name: /افزایش سقف به/ }).click();
  await expect(page.locator(".product h3").first()).toHaveText("iPhone 17 Pro");
  await expect(specs).toHaveCount(0);
});

test("unfinished sync recovers with the same budget and no page reload", async ({
  page,
}) => {
  await page.clock.install();
  let requests = 0;
  await page.route(
    "**/gateway/api/recommendations/preview?**",
    async (route) => {
      const body = route.request().postDataJSON();
      expect(body.max_price).toBe(60000000);
      const response = await route.fetch();
      const data = await response.json();
      requests++;
      if (requests === 1) {
        await route.fulfill({ json: { ...data, sync_running: true } });
      } else {
        // Simulate a newly verified quote without mutating the shared fixture.
        const spec = data.spec_suggestions[0];
        await route.fulfill({
          json: {
            ...data,
            sync_running: false,
            count: 1,
            results: [
              {
                ...spec,
                latest_price: 52000000,
                breakdown: {},
                coverage: 90,
                value_index: 50,
              },
            ],
            spec_suggestions: [],
            empty_hint: undefined,
          },
        });
      }
    },
  );
  await page.goto("/recommend");
  await button(page, "تا ۶۰ میلیون").click();
  await button(page, "مرحله بعد").click();
  await button(page, "استفاده روزمره").click();
  await button(page, "مرحله بعد").click();
  await button(page, "نمایش پیشنهادها").click();
  await expect(page.getByText(/به‌روزرسانی قیمت‌ها ادامه دارد/)).toBeVisible();
  await expect(page.getByText(/افزایش سقف به/)).toHaveCount(0);
  await page.clock.fastForward(31000);
  await expect(page.locator(".product .price")).toContainText("۵۲٬۰۰۰٬۰۰۰");
  await expect(page.getByText("پیشنهاد بر اساس مشخصات")).toHaveCount(0);
  await page.clock.fastForward(61000);
  expect(requests).toEqual(2);
});

test("budget bands, source advice and verified substitutes", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  const bands = page.getByRole("region", { name: "انتخاب بر اساس بودجه" });
  await expect(bands.locator(".product")).toHaveCount(2);
  await expect(bands.getByText(/در این بازه فعلاً/)).toHaveCount(2);
  await fits(page);
  await bands.locator(".product-link").first().click();
  await expect(
    page.getByText("برای تشخیص روند هنوز داده کافی نیست"),
  ).toBeVisible();
  await page.goto("/market?available_only=0");
  await page
    .locator(".product-link")
    .filter({ hasText: "Galaxy S25 Ultra" })
    .first()
    .click();
  await expect(
    page.getByText("جایگزین‌های موجود", { exact: true }),
  ).toBeVisible();
  await expect(page.locator(".product h3").first()).toHaveText("iPhone 17 Pro");
  await page.getByLabel("سقف بودجهٔ جایگزین‌ها").fill("60000000");
  await button(page, "اعمال سقف قیمت").click();
  await expect(page.locator(".empty")).toBeVisible();
  await fits(page);
});
