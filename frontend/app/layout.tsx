import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DocChat · Multimodal RAG",
  description: "Upload heavy PDFs with text, tables and images, and chat with them. Every answer cites its source.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
