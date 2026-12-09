import { AppSidebar } from "@/components/layout/app-sidebar"
import { PageBreadcrumb } from "@/components/layout/page-breadcrumb"
import { SidebarInset, SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar"
import { RequireLogin } from "@/features/session/components/require-login"

export default function PortalLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequireLogin>
      <SidebarProvider>
        <AppSidebar />
        <SidebarInset>
          <header className="flex h-14 shrink-0 items-center gap-2 border-b px-4">
            <SidebarTrigger />
            <PageBreadcrumb />
          </header>
          <main className="flex w-full min-w-0 flex-1 flex-col gap-6 p-4 sm:p-6 lg:p-8">{children}</main>
        </SidebarInset>
      </SidebarProvider>
    </RequireLogin>
  )
}
