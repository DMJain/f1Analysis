import Link from "next/link";

export const metadata = { title: "F1 Analysis admin" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "system-ui, sans-serif", margin: "0 auto", maxWidth: 960, padding: 16 }}>
        <nav>
          <Link href="/calendar">Calendar</Link> · <Link href="/runs">Run monitor</Link> · <Link href="/settings">Settings</Link>
        </nav>
        {children}
      </body>
    </html>
  );
}
