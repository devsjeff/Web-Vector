import "@fontsource-variable/bricolage-grotesque/index.css";
import "@fontsource-variable/hanken-grotesk/index.css";
import "./globals.css";

export const metadata = {
  title: "Web-Vector: WhatsApp replies in your voice",
  description:
    "A WhatsApp assistant that answers in the right tone for each person, learns how they write, and remembers what matters without keeping secrets.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" data-scroll-behavior="smooth">
      <body>{children}</body>
    </html>
  );
}
