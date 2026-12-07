import type { Metadata } from "next";
import "./globals.css";
import { ThemeProvider } from "next-themes";
import { AuthUserProvider } from "@/hooks/use-auth-user";
import { AppShell } from "@/components/app-shell";

export const metadata: Metadata = {
  title: "Enterprise Agentic AI Operating System (Agentic OS)",
  description:
    "Autonomous multi-agent business operations and orchestration platform transforming natural-language instructions into coordinated business workflows.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning className="h-full antialiased">
      <body className="min-h-full">
        <ThemeProvider attribute="class" defaultTheme="light" enableSystem={false}>
          <AuthUserProvider>
            <AppShell>{children}</AppShell>
          </AuthUserProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
