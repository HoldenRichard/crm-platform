'use client'

import { useState, useEffect } from 'react'
import { useRouter, useParams } from 'next/navigation'
import Link from 'next/link'
import { ChevronLeft, Loader2, CheckCircle } from 'lucide-react'
import { api } from '@/lib/api'
import type { Business, SMSTemplate } from '@/lib/types'

const TIMEZONES = [
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'America/Phoenix',
  'America/Anchorage',
  'Pacific/Honolulu',
]

const TEMPLATE_META: { purpose: string; label: string; description: string; default: string }[] = [
  {
    purpose: 'ACK',
    label: 'Acknowledgement',
    description: 'Sent immediately when a new lead comes in',
    default: "Got it — we'll reach out shortly. If urgent, reply here.",
  },
  {
    purpose: 'FOLLOWUP',
    label: 'Follow-up',
    description: 'Sent at 15 min, 4 hrs, and 24 hrs if no response',
    default: 'Quick follow-up — do you still need help with this?',
  },
  {
    purpose: 'REVIEW',
    label: 'Review Request',
    description: 'Sent after the job is marked complete',
    default: "Thanks again — if you have 30 seconds, we'd really appreciate a Google review.",
  },
]

export default function EditBusinessPage() {
  const router = useRouter()
  const params = useParams()
  const id = params.id as string

  const [business, setBusiness] = useState<Business | null>(null)
  const [fetching, setFetching] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Templates state
  const [templates, setTemplates] = useState<Record<string, string>>({})
  const [templateSaving, setTemplateSaving] = useState<Record<string, boolean>>({})
  const [templateSaved, setTemplateSaved] = useState<Record<string, boolean>>({})
  const [templateError, setTemplateError] = useState<Record<string, string | null>>({})

  useEffect(() => {
    Promise.all([
      api.businesses.get(id),
      api.businesses.templates(id),
    ])
      .then(([biz, tmplList]) => {
        setBusiness(biz)
        const map: Record<string, string> = {}
        for (const t of tmplList) {
          map[t.purpose] = t.body
        }
        setTemplates(map)
      })
      .catch(() => setError('Failed to load business'))
      .finally(() => setFetching(false))
  }, [id])

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError(null)
    setSaving(true)
    setSaved(false)

    const form = e.currentTarget
    const data = {
      name:        (form.elements.namedItem('name') as HTMLInputElement).value.trim(),
      owner_phone: (form.elements.namedItem('owner_phone') as HTMLInputElement).value.trim(),
      timezone:    (form.elements.namedItem('timezone') as HTMLSelectElement).value,
    }

    try {
      await api.businesses.update(id, data)
      setSaved(true)
      setTimeout(() => setSaved(false), 2500)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Save failed')
    } finally {
      setSaving(false)
    }
  }

  async function handleTemplateSave(purpose: string) {
    setTemplateError(prev => ({ ...prev, [purpose]: null }))
    setTemplateSaving(prev => ({ ...prev, [purpose]: true }))
    setTemplateSaved(prev => ({ ...prev, [purpose]: false }))

    try {
      await api.businesses.upsertTemplate(id, purpose, templates[purpose] || '')
      setTemplateSaved(prev => ({ ...prev, [purpose]: true }))
      setTimeout(() => setTemplateSaved(prev => ({ ...prev, [purpose]: false })), 2500)
    } catch (err) {
      setTemplateError(prev => ({
        ...prev,
        [purpose]: err instanceof Error ? err.message : 'Save failed',
      }))
    } finally {
      setTemplateSaving(prev => ({ ...prev, [purpose]: false }))
    }
  }

  if (fetching) {
    return (
      <div className="px-8 py-6 max-w-[1100px] mx-auto">
        <div className="max-w-md space-y-3">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="animate-pulse h-10 bg-white/[0.06] rounded-md" />
          ))}
        </div>
      </div>
    )
  }

  if (!business) {
    return (
      <div className="px-8 py-6 max-w-[1100px] mx-auto">
        <div className="flex flex-col items-center justify-center py-20 text-center">
          <p className="text-[13px] text-white/40">Business not found.</p>
          <Link href="/businesses" className="mt-3 text-[13px] text-[#5E6AD2] hover:underline cursor-pointer">
            Go back to Businesses
          </Link>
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
            <h1 className="text-[20px] font-semibold text-white">Edit Business</h1>
            <p className="text-[13px] text-white/40 mt-0.5 font-mono">{business.sms_number}</p>
          </div>
        </div>
      </div>

      <div className="max-w-md space-y-6">
        {/* Business settings form */}
        <form onSubmit={handleSubmit} className="bg-[#141414] border border-white/[0.06] rounded-lg p-5 space-y-4">
          {/* Read-only SMS number */}
          <div className="space-y-1">
            <label className="text-[12px] text-white/50 mb-1 block">SMS Number (read-only)</label>
            <div className="px-3 py-1.5 rounded-md bg-white/[0.02] border border-white/[0.04] text-[13px] text-white/30 font-mono">
              {business.sms_number}
            </div>
          </div>

          <Field label="Business Name" name="name" defaultValue={business.name} required />
          <Field
            label="Owner Phone"
            name="owner_phone"
            defaultValue={business.owner_phone}
            required
            helpText="Alerts are sent to this number"
          />

          <div className="space-y-1">
            <label className="text-[12px] text-white/50 mb-1 block" htmlFor="timezone">Timezone</label>
            <select
              id="timezone"
              name="timezone"
              defaultValue={business.timezone}
              className="bg-white/[0.04] border border-white/[0.08] focus:border-[#5E6AD2]/60 focus:outline-none rounded-md px-3 py-1.5 text-[13px] text-white placeholder:text-white/30 w-full cursor-pointer"
            >
              {TIMEZONES.map((tz) => (
                <option key={tz} value={tz} className="bg-[#141414]">{tz}</option>
              ))}
            </select>
          </div>

          {error && (
            <div className="bg-[#E5484D]/10 border border-[#E5484D]/20 rounded-lg px-4 py-3">
              <p className="text-[13px] text-[#E5484D]">{error}</p>
            </div>
          )}

          {saved && (
            <div className="flex items-center gap-2 bg-[#30A46C]/10 border border-[#30A46C]/20 rounded-lg px-4 py-3">
              <CheckCircle className="w-3.5 h-3.5 text-[#30A46C]" />
              <span className="text-[13px] text-[#30A46C]">Saved</span>
            </div>
          )}

          <div className="flex gap-2 pt-1">
            <button
              type="button"
              onClick={() => router.push(`/dashboard/${id}`)}
              className="flex-1 text-center bg-white/[0.06] hover:bg-white/[0.09] border border-white/[0.08] text-white/80 rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer"
            >
              View Dashboard
            </button>
            <button
              type="submit"
              disabled={saving}
              className="flex-1 flex items-center justify-center gap-2 bg-[#5E6AD2] hover:bg-[#6E7AE2] text-white rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors disabled:opacity-50 cursor-pointer"
            >
              {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
              {saving ? 'Saving…' : 'Save Changes'}
            </button>
          </div>
        </form>

        {/* SMS Templates section */}
        <div>
          <h2 className="text-[15px] font-semibold text-white mb-3">SMS Templates</h2>
          <p className="text-[12px] text-white/40 mb-4">
            Customize the automated messages sent to leads. Leave blank to use the default text.
          </p>
          <div className="space-y-3">
            {TEMPLATE_META.map(({ purpose, label, description, default: defaultText }) => (
              <div key={purpose} className="bg-[#141414] border border-white/[0.06] rounded-lg p-5 space-y-3">
                <div>
                  <p className="text-[13px] font-medium text-white">{label}</p>
                  <p className="text-[11px] text-white/40 mt-0.5">{description}</p>
                </div>
                <textarea
                  rows={3}
                  value={templates[purpose] ?? ''}
                  onChange={(e) => setTemplates(prev => ({ ...prev, [purpose]: e.target.value }))}
                  placeholder={defaultText}
                  maxLength={1600}
                  className="w-full bg-white/[0.04] border border-white/[0.08] focus:border-[#5E6AD2]/60 focus:outline-none rounded-md px-3 py-2 text-[13px] text-white placeholder:text-white/20 resize-none"
                />
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] text-white/30">
                    {(templates[purpose] || '').length}/1600
                  </span>
                  <div className="flex items-center gap-2">
                    {templateSaved[purpose] && (
                      <div className="flex items-center gap-1.5 text-[#30A46C]">
                        <CheckCircle className="w-3 h-3" />
                        <span className="text-[12px]">Saved</span>
                      </div>
                    )}
                    {templateError[purpose] && (
                      <span className="text-[12px] text-[#E5484D]">{templateError[purpose]}</span>
                    )}
                    <button
                      type="button"
                      onClick={() => handleTemplateSave(purpose)}
                      disabled={templateSaving[purpose]}
                      className="flex items-center justify-center gap-1.5 bg-[#5E6AD2] hover:bg-[#6E7AE2] text-white rounded-md px-3 py-1.5 text-[12px] font-medium transition-colors disabled:opacity-50 cursor-pointer"
                    >
                      {templateSaving[purpose] ? <Loader2 className="w-3 h-3 animate-spin" /> : null}
                      {templateSaving[purpose] ? 'Saving…' : 'Save'}
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

function Field({
  label, name, defaultValue, required, helpText,
}: {
  label: string
  name: string
  defaultValue?: string
  required?: boolean
  helpText?: string
}) {
  return (
    <div className="space-y-1">
      <label className="text-[12px] text-white/50 mb-1 block" htmlFor={name}>{label}</label>
      <input
        id={name}
        name={name}
        type="text"
        defaultValue={defaultValue}
        required={required}
        className="bg-white/[0.04] border border-white/[0.08] focus:border-[#5E6AD2]/60 focus:outline-none rounded-md px-3 py-1.5 text-[13px] text-white placeholder:text-white/30 w-full"
      />
      {helpText && <p className="text-[12px] text-white/30 mt-1">{helpText}</p>}
    </div>
  )
}
