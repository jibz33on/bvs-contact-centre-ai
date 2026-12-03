import { Card } from '../../ui/Card'
import { ComingSoon } from '../../ui/ComingSoon'
import { PageHeader } from '../../ui/PageHeader'

export function HowItWorksPage() {
  return (
    <>
      <PageHeader title="How it works" subtitle="The architecture behind the demo, in plain English." />
      <Card>
        <ComingSoon icon="info" text="The architecture walkthrough arrives in step 4." />
      </Card>
    </>
  )
}
