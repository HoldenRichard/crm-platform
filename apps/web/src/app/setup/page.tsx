'use client'

import { useState, useEffect } from 'react'
import { Copy, Check, BookOpen, ChevronDown } from 'lucide-react'
import { api } from '@/lib/api'
import type { Business } from '@/lib/types'

function CopyField({ value }: { value: string }) {
  const [copied, setCopied] = useState(false)

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // fallback: select text
    }
  }

  return (
    <div className="flex items-center gap-2 mt-1.5">
      <div className="flex-1 px-3 py-1.5 rounded-md bg-white/[0.04] border border-white/[0.08] text-[12px] text-white/60 font-mono truncate">
        {value}
      </div>
      <button
        type="button"
        onClick={handleCopy}
        className="w-8 h-8 rounded-md flex items-center justify-center bg-white/[0.06] hover:bg-white/[0.10] border border-white/[0.08] text-white/50 hover:text-white transition-colors cursor-pointer shrink-0"
        title="Copy to clipboard"
      >
        {copied ? <Check className="w-3.5 h-3.5 text-[#30A46C]" /> : <Copy className="w-3.5 h-3.5" />}
      </button>
    </div>
  )
}

function StepCard({
  step,
  title,
  children,
}: {
  step: number
  title: string
  children: React.ReactNode
}) {
  return (
    <div className="bg-[#141414] border border-white/[0.06] rounded-lg p-5">
      <div className="flex items-start gap-3">
        <div className="w-6 h-6 rounded-full bg-[#5E6AD2]/20 border border-[#5E6AD2]/30 flex items-center justify-center shrink-0 mt-0.5">
          <span className="text-[11px] font-semibold text-[#5E6AD2]">{step}</span>
        </div>
        <div className="flex-1 min-w-0">
          <h3 className="text-[13px] font-semibold text-white">{title}</h3>
          <div className="mt-2 space-y-2">{children}</div>
        </div>
      </div>
    </div>
  )
}

const DOMAIN_PLACEHOLDER = 'https://your-domain.com'

export default function SetupPage() {
  const [businesses, setBusinesses] = useState<Business[]>([])
  const [selectedId, setSelectedId] = useState<string>('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.businesses.list()
      .then((list) => {
        setBusinesses(list)
        if (list.length > 0) setSelectedId(list[0].id)
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  const bizId = selectedId || '{businessId}'

  const smsUrl = `${DOMAIN_PLACEHOLDER}/api/proxy/webhooks/sms/${bizId}`
  const twimlUrl = `${DOMAIN_PLACEHOLDER}/api/proxy/webhooks/call/twiml/${bizId}`
  const statusUrl = `${DOMAIN_PLACEHOLDER}/api/proxy/webhooks/call/status/${bizId}`

  return (
    <div className="px-8 py-6 max-w-[860px] mx-auto">
      {/* Header */}
      <div className="flex items-center gap-3 mb-6">
        <div className="w-8 h-8 rounded-md bg-[#5E6AD2]/20 border border-[#5E6AD2]/30 flex items-center justify-center shrink-0">
          <BookOpen className="w-4 h-4 text-[#5E6AD2]" />
        </div>
        <div>
          <h1 className="text-[20px] font-semibold text-white">Setup Guide</h1>
          <p className="text-[13px] text-white/40 mt-0.5">
            Configure Twilio to work with sms-enforcer
          </p>
        </div>
      </div>

      {/* Business selector */}
      <div className="mb-6 bg-[#141414] border border-white/[0.06] rounded-lg p-4">
        <label className="text-[12px] text-white/50 block mb-2">
          Select a business to auto-fill your webhook URLs
        </label>
        {loading ? (
          <div className="animate-pulse h-8 bg-white/[0.06] rounded-md" />
        ) : businesses.length === 0 ? (
          <p className="text-[13px] text-white/30 italic">
            No businesses yet. Create one first.
          </p>
        ) : (
          <div className="relative">
            <select
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              className="w-full appearance-none bg-white/[0.04] border border-white/[0.08] focus:border-[#5E6AD2]/60 focus:outline-none rounded-md px-3 py-1.5 pr-8 text-[13px] text-white cursor-pointer"
            >
              {businesses.map((b) => (
                <option key={b.id} value={b.id} className="bg-[#141414]">
                  {b.name} ({b.sms_number})
                </option>
              ))}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-white/30 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>
        )}
      </div>

      {/* Steps */}
      <div className="space-y-3">
        <StepCard step={1} title="Get a Twilio phone number">
          <p className="text-[13px] text-white/50">
            Log in to{' '}
            <a
              href="https://console.twilio.com"
              target="_blank"
              rel="noopener noreferrer"
              className="text-[#5E6AD2] hover:underline"
            >
              console.twilio.com
            </a>
            , go to <strong className="text-white/70">Phone Numbers → Manage → Buy a number</strong>,
            and purchase a number with SMS and Voice capabilities. Note the number — you&apos;ll need
            it when creating a business in sms-enforcer.
          </p>
        </StepCard>

        <StepCard step={2} title="Configure the SMS webhook">
          <p className="text-[13px] text-white/50">
            In the Twilio console, open your phone number&apos;s configuration. Under{' '}
            <strong className="text-white/70">Messaging → A message comes in</strong>, set the
            webhook URL to:
          </p>
          <CopyField value={smsUrl} />
          <p className="text-[12px] text-white/30 mt-1">
            Method: <code className="text-white/50">HTTP POST</code>
          </p>
        </StepCard>

        <StepCard step={3} title="Configure the Voice (TwiML) webhook">
          <p className="text-[13px] text-white/50">
            Under <strong className="text-white/70">Voice &amp; Fax → A call comes in</strong>, set
            the webhook URL to:
          </p>
          <CopyField value={twimlUrl} />
          <p className="text-[12px] text-white/30 mt-1">
            Method: <code className="text-white/50">HTTP POST</code>. This plays a greeting and
            optionally records a voicemail.
          </p>
        </StepCard>

        <StepCard step={4} title="Configure the Voice status callback">
          <p className="text-[13px] text-white/50">
            Still under <strong className="text-white/70">Voice &amp; Fax</strong>, set the{' '}
            <strong className="text-white/70">Call status changes</strong> URL to:
          </p>
          <CopyField value={statusUrl} />
          <p className="text-[12px] text-white/30 mt-1">
            Method: <code className="text-white/50">HTTP POST</code>. Missed calls (no-answer, busy,
            failed, canceled) are ingested as leads automatically.
          </p>
        </StepCard>

        <StepCard step={5} title="You&apos;re all set">
          <p className="text-[13px] text-white/50">
            Save the Twilio configuration. Test by sending an SMS to your Twilio number — you should
            see a new lead appear on your dashboard within seconds. For missed calls, call the number
            and hang up before it answers.
          </p>
          <p className="text-[12px] text-white/30 mt-2">
            Tip: use{' '}
            <a
              href="https://ngrok.com"
              target="_blank"
              rel="noopener noreferrer"
              className="text-[#5E6AD2] hover:underline"
            >
              ngrok
            </a>{' '}
            to expose your local dev server for testing.
          </p>
        </StepCard>
      </div>
    </div>
  )
}
