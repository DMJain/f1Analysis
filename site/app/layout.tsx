export const metadata = { title: "F1 Retrospective Ratings" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "system-ui, sans-serif", maxWidth: 960, margin: "0 auto", padding: "0 16px", lineHeight: 1.5 }}>
        <nav>
          <a href="/">Seasons</a> · <a href="/methodology">Methodology</a>
        </nav>
        {children}
      </body>
    </html>
  );
}
