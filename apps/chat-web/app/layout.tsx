import type { ReactNode } from "react";
import "./globals.css";

export const metadata = {
  title: "Pivot Chat",
  description: "LLM and knowledge base chat"
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
