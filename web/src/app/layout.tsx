import type { Metadata } from "next";
import "@fontsource-variable/archivo/wght.css";
import "@fontsource-variable/hanken-grotesk/wght.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "@fontsource/ibm-plex-mono/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-ext-400.css";
import "@fontsource/ibm-plex-mono/latin-ext-500.css";
import "@fontsource/ibm-plex-mono/latin-ext-600.css";
import "./globals.css";
import "leaflet/dist/leaflet.css";
import Header from "@/components/layout/Header";
import { LangProvider } from "@/lib/lang";

export const metadata: Metadata = {
  metadataBase: new URL("https://tulaypinoy.ph"),
  title: "Tulay Pinoy: construction, from space",
  description:
    "Completed DPWH projects across the Philippines, mapped from the public record and checked against free Sentinel-2 imagery. The map shows where construction is visible from space and where it is not. Open-source: clone it, point it at any country.",
  openGraph: {
    title: "Tulay Pinoy: construction, from space",
    description:
      "Completed DPWH projects mapped from public data and checked against Sentinel-2 imagery, showing where construction is visible from space and where it is not.",
    url: "https://tulaypinoy.ph",
    siteName: "Tulay Pinoy",
    type: "website",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        <LangProvider>
          <Header />
          <main>{children}</main>
        </LangProvider>
      </body>
    </html>
  );
}
