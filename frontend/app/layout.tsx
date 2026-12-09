import type { Metadata } from "next"
import { Geist_Mono, Inter } from "next/font/google"

import "./globals.css"
import { AppProviders } from "@/components/layout/app-providers"
import { BackgroundLights } from "@/components/layout/background-lights"
import { cn } from "@/lib/utils"

// Used where the Mac's own font (SF Pro) is not there, see --font-sans in globals.css.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter" })

const fontMono = Geist_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
})

export const metadata: Metadata = {
  title: { default: "Trinity", template: "%s · Trinity" },
  description: "Your team's private cloud on the office Mac Studios.",
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={cn("antialiased", fontMono.variable, "font-sans", inter.variable)}
    >
      {/* isolate: the lights sit behind every page but above the page colour. */}
      <body className="isolate">
        <BackgroundLights />
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  )
}
