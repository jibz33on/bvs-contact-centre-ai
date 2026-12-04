import { Link } from 'react-router'
import type { BriefingPart } from '../../lib/briefing'

export function Briefing({ parts }: { parts: BriefingPart[] }) {
  return (
    <div className="ai-box briefing">
      <b>AI briefing</b>
      <p>
        {parts.map((part, i) =>
          part.to ? (
            <Link key={i} to={part.to}>
              {part.text}
            </Link>
          ) : (
            <span key={i}>{part.text}</span>
          ),
        )}
      </p>
    </div>
  )
}
