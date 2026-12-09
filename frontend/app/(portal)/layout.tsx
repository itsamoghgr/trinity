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
          {/* A floating glass bar, level with the side bar, that stays at the top while the page scrolls,
              so the breadcrumb and side bar button are always there. */}
          <header className="sticky top-2 z-10 mx-2 mt-2 flex h-12 shrink-0 items-center gap-3 rounded-3xl bg-card px-2 pr-5 glass-surface sm:mx-4 lg:mx-6">
            <SidebarTrigger className="rounded-2xl" />
            <span aria-hidden className="h-5 w-px bg-border" />
            <PageBreadcrumb />
          </header>
          {/* Comes into focus after the lights, once, when the portal opens: the layout stays while moving between pages. */}
          <main className="flex w-full min-w-0 flex-1 animate-settle flex-col gap-6 p-4 sm:p-6 lg:p-8">{children}</main>
        </SidebarInset>
      </SidebarProvider>
    </RequireLogin>
  )
}
