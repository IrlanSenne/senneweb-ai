import { Analytics } from "@vercel/analytics/react";

import "./globals.css";

export const metadata = {
  title: "SenneWeb AI — Sites profissionais, feitos com IA",
  description:
    "Converse com o nosso assistente, veja uma pré-visualização real do seu site e publique quando aprovar.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="pt-PT">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        <link
          href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body>
        {children}
        <Analytics />
      </body>
    </html>
  );
}
