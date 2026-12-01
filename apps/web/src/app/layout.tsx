import type { Metadata } from "next";
import { Barlow_Condensed, Inter, JetBrains_Mono, Noto_Sans_Devanagari } from "next/font/google";
import { getLocale } from "next-intl/server";
import "./globals.css";

const display = Barlow_Condensed({ subsets: ["latin"], weight: ["600", "700", "800"], variable: "--font-display-next", display: "swap" });
const sans = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const mono = JetBrains_Mono({ subsets: ["latin"], weight: ["400", "600"], variable: "--font-mono-next", display: "swap" });
const deva = Noto_Sans_Devanagari({ subsets: ["devanagari", "latin"], weight: ["400", "600", "700"], variable: "--font-deva-next", display: "swap" });

export const metadata: Metadata = {
  title: "Kanta — Freight bill audit",
  description: "Kanta audits transporter freight bills on WhatsApp, in Hindi and English, against your rate contracts.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const locale = await getLocale();
  return (
    <html lang={locale} className={`${display.variable} ${sans.variable} ${mono.variable} ${deva.variable} h-full antialiased`}>
      <body className="min-h-full flex flex-col">
        {children}
      </body>
    </html>
  );
}
