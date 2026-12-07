import { Card } from '../../ui/Card'
import { PageHeader } from '../../ui/PageHeader'
import { DOCUMENT_FLOW, REQUEST_FLOW, SAFEGUARDS } from './content'
import { FlowSteps } from './FlowSteps'
import { PartsTable } from './PartsTable'

export function HowItWorksPage() {
  return (
    <>
      <PageHeader
        title="How it works"
        subtitle="What happens when a customer gets in touch, and what it runs on."
      />
      <div className="about">
        <Card title="When a customer asks">
          <FlowSteps steps={REQUEST_FLOW} label="Request flow" />
        </Card>
        <Card title="When a customer sends a passport">
          <FlowSteps steps={DOCUMENT_FLOW} label="Passport flow" />
        </Card>
        <Card title="What it runs on">
          <PartsTable />
        </Card>
        <Card title="Safeguards">
          <ul className="plain-list">
            {SAFEGUARDS.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  )
}
