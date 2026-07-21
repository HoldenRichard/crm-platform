'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import { ChevronLeft, Loader2, CheckCircle } from 'lucide-react'

const TIMEZONES = [
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'America/Phoenix',
  'America/Anchorage',
  'Pacific/Honolulu',
]

export default function NewBusinessPage() {
  const router = useRouter()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError(null)
    setLoading(true)

    const form = e.currentTarget
    const data = {
      name:        (form.elements.namedItem('name') as HTMLInputElement).value.trim(),
      owner_phone: (form.elements.namedItem('owner_phone') as HTMLInputElement).value.trim(),
      sms_number:  (form.elements.namedItem('sms_number') as HTMLInputElement).value.trim(),
      timezone:    (form.elements.namedItem('timezone') as HTMLSelectElement).value,
    }

    try {
      const res = await fetch('/api/proxy/crm/businesses', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.detail || `Error ${res.status}`)
      }
      const { id } = await res.json()
      setSuccess(data.name)
      setTimeout(() => router.push(`/dashboard/${id}`), 1200)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
      setLoading(false)
    }
  }

  if (success) {
    return (
      <div className="px-8 py-6 max-w-[1100px] mx-auto">
        <div className="flex flex-col items-center justify-center py-20 text-center space-y-4">
          <div className="w-10 h-10 rounded-lg bg-[#30A46C]/10 border border-[#30A46C]/20 flex items-center justify-center">
            <CheckCircle className="w-5 h-5 text-[#30A46C]" />
          </div>
          <div>
            <h2 className="text-[15px] font-semibold text-white">{success} created</h2>
            <p className="text-[13px] text-white/40 mt-1">Redirecting to dashboard…</p>
          </div>
          <div className="w-32 mx-auto h-0.5 bg-white/[0.06] rounded-full overflow-hidden">
            <div className="h-full bg-[#5E6AD2] rounded-full animate-[grow_1.2s_ease-in-out_forwards]" />
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="px-8 py-6 max-w-[1100px] mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <Link
            href="/businesses"
            className="w-7 h-7 rounded-md flex items-center justify-center text-white/40 hover:text-white hover:bg-white/[0.06] transition-colors cursor-pointer"
          >
            <ChevronLeft className="w-4 h-4" />
          </Link>
          <div>
            <h1 className="text-[20px] font-semibold text-white">Add Business</h1>
            <p className="text-[13px] text-white/40 mt-0.5">Connect a business to enforce leads</p>
          </div>
        </div>
      </div>

      <div className="max-w-md">
        <form onSubmit={handleSubmit} className="bg-[#141414] border border-white/[0.06] rounded-lg p-5 space-y-4">
          <Field label="Business Name" name="name" placeholder="Apex Plumbing LLC" required />
          <Field
            label="Owner Phone"
            name="owner_phone"
            placeholder="+15551234567"
            required
            helpText="Alerts are sent to this number"
          />
          <Field
            label="SMS Number (Twilio)"
            name="sms_number"
            placeholder="+18005551234"
            required
            helpText="The number leads text in to"
          />

          <div className="space-y-1">
            <label className="text-[12px] text-white/50 mb-1 block" htmlFor="timezone">
              Timezone
            </label>
            <select
              id="timezone"
              name="timezone"
              defaultValue="America/New_York"
              className="bg-white/[0.04] border border-white/[0.08] focus:border-[#5E6AD2]/60 focus:outline-none rounded-md px-3 py-1.5 text-[13px] text-white placeholder:text-white/30 w-full cursor-pointer"
            >
              {TIMEZONES.map((tz) => (
                <option key={tz} value={tz} className="bg-[#141414]">
                  {tz}
                </option>
              ))}
            </select>
          </div>

          {error && (
            <div className="bg-[#E5484D]/10 border border-[#E5484D]/20 rounded-lg px-4 py-3">
              <p className="text-[13px] text-[#E5484D]">{error}</p>
            </div>
          )}

          <div className="flex gap-2 pt-1">
            <Link
              href="/businesses"
              className="flex-1 text-center bg-white/[0.06] hover:bg-white/[0.09] border border-white/[0.08] text-white/80 rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer"
            >
              Cancel
            </Link>
            <button
              type="submit"
              disabled={loading}
              className="flex-1 flex items-center justify-center gap-2 bg-[#5E6AD2] hover:bg-[#6E7AE2] text-white rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
              {loading ? 'Creating…' : 'Create Business'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function Field({
  label, name, placeholder, required, helpText,
}: {
  label: string
  name: string
  placeholder: string
  required?: boolean
  helpText?: string
}) {
  return (
    <div className="space-y-1">
      <label className="text-[12px] text-white/50 mb-1 block" htmlFor={name}>
        {label}
      </label>
      <input
        id={name}
        name={name}
        type="text"
        placeholder={placeholder}
        required={required}
        className="bg-white/[0.04] border border-white/[0.08] focus:border-[#5E6AD2]/60 focus:outline-none rounded-md px-3 py-1.5 text-[13px] text-white placeholder:text-white/30 w-full"
      />
      {helpText && <p className="text-[12px] text-white/30 mt-1">{helpText}</p>}
    </div>
  )
}
