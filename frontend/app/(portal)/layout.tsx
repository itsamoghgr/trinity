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
          {/* Stays at the top while the page scrolls, so the breadcrumb and sidebar button are always there. */}
          <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center gap-2 border-b bg-background/95 px-4 backdrop-blur supports-[backdrop-filter]:bg-background/80">
            <SidebarTrigger />
            <PageBreadcrumb />
          </header>
          <main className="flex w-full min-w-0 flex-1 flex-col gap-6 p-4 sm:p-6 lg:p-8">{children}</main>
        </SidebarInset>
      </SidebarProvider>
    </RequireLogin>
  )
}
