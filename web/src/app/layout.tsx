import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = { title: "FIBA Statistics Cloud", description: "Automatic FIBA match and statistics platform" };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
