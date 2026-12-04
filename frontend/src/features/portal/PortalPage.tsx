import { useRef, useState } from 'react'
import { SAMPLE_CHIPS } from '../../lib/assistant'
import { Icon, type IconName } from '../../ui/Icon'
import { usePageTitle } from '../../ui/usePageTitle'
import { CallDialog } from '../call/CallDialog'
import { ChatWidget } from '../chat/ChatWidget'
import { useChat } from '../chat/useChat'

const TOPICS: ReadonlyArray<{ icon: IconName; title: string; text: string; ask: string }> = [
  { icon: 'status', title: 'Application status', text: 'Where is my visa or attestation?', ask: 'What is the status of my application?' },
  { icon: 'upload', title: 'Documents', text: 'Passport, visa copy or Emirates ID', ask: 'Which documents are missing?' },
  { icon: 'calendar', title: 'Appointments', text: 'Book, move or cancel a slot', ask: 'I need to reschedule my appointment' },
  { icon: 'question', title: 'Questions', text: 'Fees, steps and opening hours', ask: 'What are your opening hours?' },
  { icon: 'alert', title: 'Complaints', text: 'Something went wrong? Tell us', ask: 'I want to make a complaint, my visa is late' },
]

export function PortalPage() {
  usePageTitle('Help centre')
  const { chat, send } = useChat()
  const [isChatOpen, setChatOpen] = useState(false)
  const [isCallOpen, setCallOpen] = useState(false)
  const opener = useRef<HTMLElement | null>(null)

  function openChat(question?: string) {
    opener.current = document.activeElement as HTMLElement | null
    setChatOpen(true)
    if (question) send(question)
  }

  function closeChat() {
    setChatOpen(false)
    opener.current?.focus()
  }

  return (
    <main id="main" tabIndex={-1} className="portal">
      <section className="hero">
        <span className="eyebrow">Customer help centre</span>
        <h1>How can we help today?</h1>
        <p>
          Ask about your application, send documents or book an appointment. Our assistant answers right away and
          passes anything it cannot solve to a person, with your case already written up.
        </p>
        <div className="hero-actions">
          <button type="button" className="btn btn-primary btn-lg" onClick={() => openChat()}>
            <Icon name="chat" /> {chat.messages.length ? 'Continue the chat' : 'Start a chat'}
            {chat.unreadReplies > 0 && <span className="badge">{chat.unreadReplies} new</span>}
          </button>
          <button type="button" className="btn btn-lg" onClick={() => setCallOpen(true)}>
            <Icon name="phone" /> Call us
          </button>
        </div>
      </section>

      <section className="scenario">
        <div>
          <b>Try a real case: Aisha Khan, BVS-10234</b>
          <p className="muted">
            Her residence visa is 14 days late and she is unhappy. Send her complaint, then switch to the staff console
            to see the ticket the AI created.
          </p>
        </div>
        <button type="button" className="btn btn-primary" onClick={() => openChat(SAMPLE_CHIPS.aisha.say)}>
          Play Aisha&apos;s case
        </button>
      </section>

      <section className="topics" aria-label="Common topics">
        {TOPICS.map((topic) => (
          <button key={topic.title} type="button" className="topic" onClick={() => openChat(topic.ask)}>
            <Icon name={topic.icon} size={22} />
            <b>{topic.title}</b>
            <span>{topic.text}</span>
          </button>
        ))}
      </section>

      {isChatOpen && <ChatWidget onClose={closeChat} />}
      {isCallOpen && <CallDialog onClose={() => setCallOpen(false)} />}
    </main>
  )
}
