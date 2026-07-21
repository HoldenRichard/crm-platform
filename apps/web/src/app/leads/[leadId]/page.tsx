import { serverApi } from '@/lib/serverApi'
import { LeadDetail } from '@/components/leads/LeadDetail'

export const dynamic = 'force-dynamic'

interface Props {
  params: { leadId: string }
}

export default async function LeadPage({ params }: Props) {
  const { leadId } = params
  const thread = await serverApi.leads.smsThread(leadId)
  return <LeadDetail leadId={leadId} initialThread={thread} />
}
