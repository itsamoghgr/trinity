import { DeveloperNavigation } from "@/components/layout/developer-navigation"

export default function DeveloperLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-6 lg:flex-row">
      <DeveloperNavigation />
      <div className="flex min-w-0 flex-1 flex-col gap-6">{children}</div>
    </div>
  )
}
