import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "RAG PDF Cloud",
  description: "论文知识库检索与问答",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
