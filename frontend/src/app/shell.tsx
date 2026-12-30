import { useQuery } from '@tanstack/react-query'
import { ChevronDown, CircleCheck, LogOut, Menu, TriangleAlert, UserRound } from 'lucide-react'
import { DropdownMenu } from 'radix-ui'
import { Suspense, useState } from 'react'
import { Link, NavLink, Outlet } from 'react-router'
import { Avatar } from '@/components/avatar'
import { Logo } from '@/components/logo'
import { Sheet } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { AlertSoundButton, NewAlerts, UnreadCount } from '@/features/alerts/new-alerts'
import { useCan, useLogout, useUser } from '@/features/auth/use-auth'
import { api } from '@/lib/api'
import { plural } from '@/lib/format'
import { cn } from '@/lib/utils'
import { NAVIGATION } from './navigation'

export function AppShell() {
  const [menuOpen, setMenuOpen] = useState(false)
  const can = useCan()
  return (
    <div className="min-h-dvh lg:pl-60">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-card px-3 py-2 shadow-pop focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>
      <aside className="fixed inset-y-0 left-0 hidden w-60 bg-navy-900 lg:block">
        <SidebarContent />
      </aside>
      <Sheet
        open={menuOpen}
        onOpenChange={setMenuOpen}
        title="Navigation"
        side="left"
        className="bg-navy-900"
        closeClassName="text-navy-200 hover:bg-navy-700 hover:text-white"
      >
        <SidebarContent onNavigate={() => setMenuOpen(false)} />
      </Sheet>
      <Topbar onOpenMenu={() => setMenuOpen(true)} />
      <main id="main" className="mx-auto max-w-[1560px] px-4 py-6 sm:px-6">
        <Suspense fallback={<Skeleton className="h-96" />}>
          <Outlet />
        </Suspense>
      </main>
      {can('alerts.review') && <NewAlerts />}
    </div>
  )
}

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const can = useCan()
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-15 shrink-0 items-center px-4">
        <Logo />
      </div>
      {/* The reserved 10px for the scrollbar plus pr-0.5 equal pl-3, so the links stay centred. */}
      <nav
        aria-label="Main"
        className="flex-1 space-y-5 overflow-y-auto py-3 pr-0.5 pl-3 [--scrollbar-thumb-hover:var(--color-navy-300)] [--scrollbar-thumb:var(--color-navy-600)] [scrollbar-gutter:stable]"
      >
        {NAVIGATION.map(({ heading, items }) => {
          const visible = items.filter((item) => can(item.permission) && !item.hidden?.(can))
          if (!visible.length) return null
          return (
            <div key={items[0].path}>
              <h2 className="px-2.5 pb-1.5 text-xs text-navy-300">
                {typeof heading === 'string' ? heading : heading(can)}
              </h2>
              <ul className="space-y-0.5">
                {visible.map(({ path, label, icon: Icon }) => (
                  <li key={path}>
                    <NavLink
                      to={path}
                      onClick={onNavigate}
                      className={({ isActive }) =>
                        cn(
                          'flex h-9 items-center gap-2.5 rounded-md px-2.5 text-navy-200 transition-colors hover:bg-navy-800 hover:text-white',
                          isActive && 'bg-navy-700 font-medium text-white hover:bg-navy-700',
                        )
                      }
                    >
                      <Icon aria-hidden className="size-4" />
                      {typeof label === 'string' ? label : label(can)}
                      {path === '/alerts' && can('alerts.review') && <UnreadCount />}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          )
        })}
      </nav>
      <p className="border-t border-white/10 px-5 py-4 text-xs leading-relaxed text-navy-300">
        AI findings are indications. An authorized officer makes every decision.
      </p>
    </div>
  )
}

function Topbar({ onOpenMenu }: { onOpenMenu: () => void }) {
  const can = useCan()
  return (
    <header className="sticky top-0 z-30 flex h-15 items-center gap-3 border-b bg-card px-4 sm:px-6">
      <button
        type="button"
        onClick={onOpenMenu}
        aria-label="Open navigation"
        className="-ml-1 grid size-9 place-items-center rounded-md hover:bg-accent lg:hidden"
      >
        <Menu className="size-5" />
      </button>
      <div className="ml-auto flex items-center gap-1 sm:gap-3">
        <SystemStatus />
        {can('alerts.review') && <AlertSoundButton />}
        <UserMenu />
      </div>
    </header>
  )
}

function SystemStatus() {
  const runsSystem = useCan()('settings.manage')
  const { data, isError } = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    refetchInterval: 30_000,
  })
  if (!data && !isError) return null

  const attention = data?.components.filter((part) => part.status !== 'operational').length ?? 0
  const healthy = !isError && attention === 0
  const text = isError
    ? 'Server not answering'
    : healthy
      ? 'All systems working'
      : `${plural(attention, 'system')} not ready`
  const Icon = healthy ? CircleCheck : TriangleAlert
  const content = (
    <>
      <Icon aria-hidden className={cn('size-4', healthy ? 'text-ok' : 'text-high')} />
      <span className="max-md:sr-only">{text}</span>
    </>
  )
  const look = 'flex h-9 items-center gap-1.5 rounded-md px-2.5 text-[13px] text-muted-foreground'
  // The details are for administrators, under System Health.
  if (!runsSystem)
    return (
      <p title={text} className={look}>
        {content}
      </p>
    )
  return (
    <Link
      to="/system-health"
      title={text}
      className={cn(look, 'hover:bg-accent hover:text-foreground')}
    >
      {content}
    </Link>
  )
}

function UserMenu() {
  const user = useUser()
  const logout = useLogout()
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className="flex h-11 items-center gap-2.5 rounded-md px-1.5 text-left hover:bg-accent">
        <Avatar user={user} />
        <span className="leading-tight max-sm:sr-only">
          <span className="block font-medium">{user.full_name}</span>
          <span className="block text-xs text-muted-foreground">{user.role_label}</span>
        </span>
        <ChevronDown aria-hidden className="size-4 text-muted-foreground" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={6}
          className="z-50 min-w-52 animate-fade-in rounded-md border bg-popover p-1 shadow-pop"
        >
          <DropdownMenu.Label className="px-2.5 py-2 text-[13px] text-muted-foreground">
            Signed in as <span className="font-medium text-foreground">{user.username}</span>
          </DropdownMenu.Label>
          <DropdownMenu.Separator className="my-1 h-px bg-border" />
          <DropdownMenu.Item
            asChild
            className="flex cursor-pointer items-center gap-2 rounded-sm px-2.5 py-2 outline-none data-highlighted:bg-accent"
          >
            <Link to="/profile">
              <UserRound aria-hidden className="size-4" /> My profile
            </Link>
          </DropdownMenu.Item>
          <DropdownMenu.Item
            onSelect={() => logout.mutate()}
            className="flex cursor-pointer items-center gap-2 rounded-sm px-2.5 py-2 outline-none data-highlighted:bg-accent"
          >
            <LogOut aria-hidden className="size-4" /> Sign out
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}
