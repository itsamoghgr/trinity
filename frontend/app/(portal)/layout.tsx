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
              so the breadcrumb and side bar button are always there. Text scrolling past is blurred away above and
              under it by a blur that fades out at its lower edge; the blur adds no colour, so the background
              lights carry on behind it without an edge. */}
          <div className="sticky top-0 z-10 px-2 pt-2 pb-4 sm:px-4 lg:px-6">
            <div
              aria-hidden
              className="pointer-events-none absolute inset-0 -z-10 backdrop-blur-2xl [-webkit-mask-image:linear-gradient(to_bottom,black_55%,transparent)] [mask-image:linear-gradient(to_bottom,black_55%,transparent)]"
            />
            <header className="flex h-12 shrink-0 items-center gap-3 rounded-3xl bg-card px-2 pr-5 glass-surface">
              <SidebarTrigger className="rounded-2xl" />
              <span aria-hidden className="h-5 w-px bg-border" />
              <PageBreadcrumb />
            </header>
          </div>
          {/* Comes into focus after the lights, once, when the portal opens: the layout stays while moving between pages. */}
          <main className="flex w-full min-w-0 flex-1 animate-settle flex-col gap-6 p-4 sm:p-6 lg:p-8">{children}</main>
        </SidebarInset>
      </SidebarProvider>
    </RequireLogin>
  )
}
