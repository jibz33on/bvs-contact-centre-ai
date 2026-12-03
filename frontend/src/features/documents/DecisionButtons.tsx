import { clockTime, newId } from '../../lib/clock'
import { useCase } from '../../store/caseContext'
import type { AnalysedDocument } from '../../store/documentSelectors'
import type { DocumentDecision } from '../../store/types'

/** Approve, or ask for a replacement. The customer hears about it in their chat. */
export function DecisionButtons({ item }: { item: AnalysedDocument }) {
  const { dispatch } = useCase()
  const { doc, scan, outcome } = item
  const type = scan.type.toLowerCase()
  const passed = outcome.status === 'passed'

  function decide(decision: DocumentDecision) {
    const at = clockTime()
    const chatNote =
      decision === 'approved'
        ? `Our documents team approved your ${type}.`
        : `Our documents team asked for a new ${type}: ${outcome.reason.toLowerCase()}. Please send a replacement here.`
    const verb = decision === 'approved' ? 'approved' : 'asked for a new'
    dispatch({ type: 'documentDecided', id: doc.id, decision, at, messageId: newId(), chatNote })
    dispatch({
      type: 'eventLogged',
      event: { id: newId(), text: `Staff ${verb} ${type} for ${doc.customer}`, at, link: `/staff/documents/${doc.id}` },
    })
  }

  return (
    <div className="decision-buttons">
      {passed ? (
        <>
          <button type="button" className="btn btn-primary" onClick={() => decide('approved')}>
            Approve
          </button>
          <button type="button" className="btn" onClick={() => decide('replacement-requested')}>
            Ask for a replacement
          </button>
        </>
      ) : (
        <>
          <button type="button" className="btn btn-primary" onClick={() => decide('replacement-requested')}>
            {outcome.fix ?? 'Ask for a replacement'}
          </button>
          <button type="button" className="btn" onClick={() => decide('approved')}>
            Approve anyway
          </button>
        </>
      )}
    </div>
  )
}
