// Shows message text with **bold** and line breaks. Builds React elements,
// never HTML strings, so customer text cannot inject markup.
import { Fragment } from 'react'

export function RichText({ text }: { text: string }) {
  return (
    <>
      {text.split('\n').map((line, i) => (
        <Fragment key={i}>
          {i > 0 && <br />}
          {line.split('**').map((part, j) => (j % 2 === 1 ? <b key={j}>{part}</b> : part))}
        </Fragment>
      ))}
    </>
  )
}
