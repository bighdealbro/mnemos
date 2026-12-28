import type { Metadata } from "next";
import { AuthProvider } from "@/hooks/useAuth";
import "./globals.css";

export const metadata: Metadata = {
  title: "Mnemos — Personal Network of Knowledge",
  description:
    "Knowledge-driven AI learning assistant combining hybrid RAG, persistent memory, and dynamic knowledge graphs.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-white text-[#171717] antialiased">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
