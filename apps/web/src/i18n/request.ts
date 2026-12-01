import { cookies } from "next/headers";
import { getRequestConfig } from "next-intl/server";

export const locales = ["en", "hi"] as const;
export type Locale = (typeof locales)[number];
export const LOCALE_COOKIE = "locale";

export default getRequestConfig(async () => {
  const store = await cookies();
  const c = store.get(LOCALE_COOKIE)?.value;
  const locale: Locale = c === "hi" ? "hi" : "en";
  return {
    locale,
    messages: (await import(`../../messages/${locale}.json`)).default,
  };
});
