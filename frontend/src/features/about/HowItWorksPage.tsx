import { Card } from '../../ui/Card'
import { PageHeader } from '../../ui/PageHeader'
import { DOCUMENT_FLOW, NEXT_IDEA, REQUEST_FLOW, SAFEGUARDS, SCALING } from './content'
import { FlowSteps } from './FlowSteps'
import { PartsTable } from './PartsTable'

function BulletList({ items }: { items: readonly string[] }) {
  return (
    <ul className="plain-list">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  )
}

export function HowItWorksPage() {
  return (
    <>
      <PageHeader
        title="How it works"
        subtitle="What happens to a customer request, what runs today, and what production adds."
      />
      <div className="about">
        <Card title="What happens to a request">
          <FlowSteps steps={REQUEST_FLOW} label="Request flow" />
        </Card>
        <Card title="What happens to a document">
          <FlowSteps steps={DOCUMENT_FLOW} label="Document flow" />
        </Card>
        <Card title="Today and in production">
          <PartsTable />
        </Card>
        <div className="about-pair">
          <Card title="Safeguards">
            <BulletList items={SAFEGUARDS} />
          </Card>
          <Card title="Growing with demand">
            <BulletList items={SCALING} />
          </Card>
        </div>
        <Card title={NEXT_IDEA.title}>
          <p>{NEXT_IDEA.text}</p>
        </Card>
      </div>
    </>
  )
}
