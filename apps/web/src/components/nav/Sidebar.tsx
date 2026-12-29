'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useKindeBrowserClient } from '@kinde-oss/kinde-auth-nextjs'
import { Building2, Zap, LogOut, LayoutDashboard, AlertTriangle, BookOpen } from 'lucide-react'
import { cn } from '@/lib/utils'

export function Sidebar() {
  const pathname = usePathname()
  const { user } = useKindeBrowserClient()
  const displayName = user?.given_name || user?.email?.split('@')[0] || 'Account'

  // Extract businessId from URL if we're inside a business context
  const businessMatch = pathname.match(/\/(dashboard|failures)\/([^/]+)/)
  const businessId = businessMatch ? businessMatch[2] : null

  const primaryLinks = [
    { href: '/businesses', label: 'Businesses', icon: Building2 },
    { href: '/setup', label: 'Setup Guide', icon: BookOpen },
  ]

  const businessLinks = businessId
    ? [
        { href: `/dashboard/${businessId}`, label: 'Dashboard', icon: LayoutDashboard },
        { href: `/failures/${businessId}`, label: 'Failures', icon: AlertTriangle },
      ]
    : []

  return (
    <aside className="fixed top-0 left-0 h-full w-[220px] bg-[#111111] border-r border-white/[0.06] flex flex-col z-50">
      {/* Logo */}
      <div className="h-[52px] flex items-center px-4 border-b border-white/[0.06] shrink-0">
        <Link href="/businesses" className="flex items-center gap-2.5 cursor-pointer">
          <div className="w-6 h-6 rounded-md bg-[#5E6AD2]/20 border border-[#5E6AD2]/30 flex items-center justify-center shrink-0">
            <Zap className="w-3 h-3 text-[#5E6AD2]" />
          </div>
          <span className="text-[13px] font-medium text-white/80 tracking-tight">
            CRM <span className="text-[#5E6AD2]">Platform</span>
          </span>
        </Link>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-2 py-3 space-y-0.5 overflow-y-auto">
        {primaryLinks.map(({ href, label, icon: Icon }) => {
          const active = pathname.startsWith(href) && !businessLinks.some(b => pathname.startsWith(b.href))
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                'flex items-center gap-2.5 h-8 px-3 rounded-md text-[13px] font-medium transition-colors cursor-pointer',
                active
                  ? 'bg-white/[0.08] text-white border-l-2 border-[#5E6AD2] pl-[10px]'
                  : 'text-white/60 hover:text-white hover:bg-white/[0.04]'
              )}
            >
              <Icon className="w-3.5 h-3.5 shrink-0" />
              {label}
            </Link>
          )
        })}

        {businessLinks.length > 0 && (
          <>
            <div className="pt-3 pb-1 px-3">
              <span className="text-[11px] uppercase tracking-wide text-white/30 font-medium">
                Business
              </span>
            </div>
            {businessLinks.map(({ href, label, icon: Icon }) => {
              const active = pathname.startsWith(href)
              return (
                <Link
                  key={href}
                  href={href}
                  className={cn(
                    'flex items-center gap-2.5 h-8 px-3 rounded-md text-[13px] font-medium transition-colors cursor-pointer',
                    active
                      ? 'bg-white/[0.08] text-white border-l-2 border-[#5E6AD2] pl-[10px]'
                      : 'text-white/60 hover:text-white hover:bg-white/[0.04]'
                  )}
                >
                  <Icon className="w-3.5 h-3.5 shrink-0" />
                  {label}
                </Link>
              )
            })}
          </>
        )}
      </nav>

      {/* Bottom account section */}
      {user && (
        <div className="border-t border-white/[0.06] px-3 py-3 shrink-0">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-6 h-6 rounded-full bg-white/[0.08] flex items-center justify-center shrink-0">
                <span className="text-[10px] text-white/60 font-medium uppercase">
                  {displayName.charAt(0)}
                </span>
              </div>
              <span className="text-[12px] text-white/40 truncate">{displayName}</span>
            </div>
            <Link
              href="/api/auth/logout"
              className="w-7 h-7 rounded-md flex items-center justify-center text-white/40 hover:text-white hover:bg-white/[0.06] transition-colors cursor-pointer shrink-0"
              title="Sign out"
            >
              <LogOut className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>
      )}
    </aside>
  )
}
