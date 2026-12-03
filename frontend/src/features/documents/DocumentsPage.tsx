import { Card } from '../../ui/Card'
import { ComingSoon } from '../../ui/ComingSoon'
import { PageHeader } from '../../ui/PageHeader'

export function DocumentsPage() {
  return (
    <>
      <PageHeader
        title="Documents"
        subtitle="Passports, visa copies and Emirates IDs uploaded by customers, grouped by customer."
      />
      <Card>
        <ComingSoon
          icon="documents"
          text="Uploads, extracted fields, automatic checks and staff decisions arrive in step 3."
        />
      </Card>
    </>
  )
}
