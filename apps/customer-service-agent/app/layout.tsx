import type { ReactNode } from "react";
import "./globals.css";

export const metadata = {
  title: "Customer Service Agent",
  description: "Pivot customer service agent workspace"
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
