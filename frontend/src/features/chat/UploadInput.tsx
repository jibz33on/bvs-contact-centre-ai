import type { Ref } from 'react'

/** The file types the backend accepts. The server checks the real bytes too. */
export const ACCEPTED_FILES = '.pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg'

/** A hidden file picker, opened by the chat's "Upload …" button. */
export function UploadInput({ ref, onFiles }: { ref: Ref<HTMLInputElement>; onFiles: (files: File[]) => void }) {
  return (
    <input
      ref={ref}
      type="file"
      className="sr-only"
      accept={ACCEPTED_FILES}
      multiple
      tabIndex={-1}
      aria-hidden="true"
      onChange={(event) => {
        const files = Array.from(event.target.files ?? [])
        event.target.value = '' // the same file can be picked again after a rejection
        if (files.length) onFiles(files)
      }}
    />
  )
}
