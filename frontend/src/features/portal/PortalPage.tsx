import { Icon, type IconName } from '../../ui/Icon'

const TOPICS: ReadonlyArray<{ icon: IconName; title: string; text: string }> = [
  { icon: 'status', title: 'Application status', text: 'Where is my visa or attestation?' },
  { icon: 'upload', title: 'Upload documents', text: 'Passport, visa copy or Emirates ID' },
  { icon: 'calendar', title: 'Appointments', text: 'Book, move or cancel a slot' },
  { icon: 'question', title: 'Questions', text: 'Fees, steps and opening hours' },
  { icon: 'alert', title: 'Complaints', text: 'Something went wrong? Tell us' },
]

// Chat and call open here in step 2. For now the buttons show where they will live.
export function PortalPage() {
  return (
    <main className="portal">
      <section className="hero">
        <span className="eyebrow">Customer help centre</span>
        <h1>How can we help today?</h1>
        <p>
          Ask about your application, upload documents or book an appointment. Our assistant answers right away and
          passes anything it cannot solve to a person, with your case already written up.
        </p>
        <div className="hero-actions">
          <button type="button" className="btn btn-primary btn-lg" disabled title="Arrives in the next build step">
            <Icon name="chat" /> Start a chat
          </button>
          <button type="button" className="btn btn-lg" disabled title="Arrives in the next build step">
            <Icon name="phone" /> Call us
          </button>
        </div>
      </section>

      <section className="topics" aria-label="Common topics">
        {TOPICS.map((topic) => (
          <div key={topic.title} className="topic">
            <Icon name={topic.icon} size={22} />
            <b>{topic.title}</b>
            <span>{topic.text}</span>
          </div>
        ))}
      </section>

      <section className="scenario">
        <div>
          <b>Try a real case: Aisha Khan, BVS-10234</b>
          <p className="muted">
            Her residence visa is 14 days late and she is unhappy. Follow her complaint from the chat to a staff
            ticket, a document check and a reply.
          </p>
        </div>
      </section>
    </main>
  )
}
