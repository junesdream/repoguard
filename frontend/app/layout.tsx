import type { Metadata } from "next";
import Link from "next/link";
import { CodeRain } from "@/components/code-rain";
import { Logo } from "@/components/logo";
import "./globals.css";

export const metadata: Metadata = {
  title: "RepoGuard",
  description: "Review pull requests for security issues and team rules",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="flex min-h-dvh flex-col bg-black text-zinc-100 antialiased">
        <CodeRain />
        <header className="border-b border-[#c0c0c0] bg-black shadow-[0_2px_12px_rgba(192,192,192,0.45)]">
          <div className="mx-auto flex max-w-3xl items-center px-4 py-3">
            <Link href="/" className="flex items-center gap-3 text-3xl font-semibold tracking-tight">
              <Logo className="size-12" />
              RepoGuard
            </Link>
          </div>
        </header>
        <div className="flex-1">{children}</div>
        <footer className="border-t border-[#c0c0c0] bg-black shadow-[0_-2px_12px_rgba(192,192,192,0.45)] px-4 py-4 text-center text-sm text-zinc-400">
          AI pull request review with human approval · by{" "}
          <span className="bg-[linear-gradient(90deg,#f87171,#fb923c,#facc15,#4ade80,#60a5fa,#c084fc)] bg-clip-text font-semibold text-transparent">
            RainbowDev
          </span>{" "}
          ·{" "}
          <a
            href="https://github.com/junesdream/repoguard"
            target="_blank"
            rel="noopener noreferrer"
            className="text-[#c0c0c0] underline [text-shadow:0_0_8px_rgba(192,192,192,0.8)] hover:text-white"
          >
            GitHub
          </a>
        </footer>
      </body>
    </html>
  );
}
