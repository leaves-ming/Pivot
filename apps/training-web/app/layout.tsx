import type { ReactNode } from "react";
import "./globals.css";

export const metadata = {
  title: "Pivot Training",
  description: "AI employee training workspace"
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
