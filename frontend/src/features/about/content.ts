// The words on the How it works page, kept apart from the layout.

export type Stage = 'demo' | 'aws' | 'planned'

export const STAGE_LABEL: Record<Stage, string> = {
  demo: 'Live in this demo',
  aws: 'Running on AWS',
  planned: 'Planned',
}

export interface FlowStep {
  title: string
  text: string
}

export const REQUEST_FLOW: readonly FlowStep[] = [
  { title: 'Customer asks', text: 'By chat, phone, email or a document upload.' },
  { title: 'AI understands', text: 'Finds the intent, the reference, the travel date and how sure it is.' },
  { title: 'Answers or hands over', text: 'Simple questions are answered at once. Anything else becomes a ticket.' },
  { title: 'Ticket is filed', text: 'Priority by written rule, routed to a team, SLA set, customer acknowledged.' },
  { title: 'Staff finish it', text: 'The case arrives written up. Staff reply, reassign or resolve.' },
  { title: 'Dashboard learns', text: 'Every request feeds the volumes, categories and rejection trends.' },
]

export const DOCUMENT_FLOW: readonly FlowStep[] = [
  { title: 'Upload', text: 'Passport, visa copy or Emirates ID, from chat or the web form.' },
  { title: 'Read', text: 'OCR reads the fields and the machine-readable lines, with a confidence for each.' },
  { title: 'Check', text: 'Expiry, name match with the application, check digits and number format.' },
  { title: 'Flag', text: 'Clear sets pass. Anything doubtful goes to a person with the reason.' },
  { title: 'Decide', text: 'Staff approve or ask for a replacement. The customer hears back in chat.' },
]

export interface Part {
  name: string
  today: string
  production: string
  stage: Stage
}

export const PARTS: readonly Part[] = [
  {
    name: 'Chat assistant',
    today: 'Intent rules in the browser with sample applications.',
    production: 'Amazon Bedrock (Nova Pro, Nova Lite as fallback) behind the FastAPI backend.',
    stage: 'demo',
  },
  {
    name: 'Phone',
    today: 'A scripted call that runs the same ticket steps as the chat.',
    production: 'Amazon Connect answers; speech-to-text feeds the same assistant.',
    stage: 'demo',
  },
  {
    name: 'Tickets and routing',
    today: 'Created and updated in the browser, saved in local storage.',
    production: 'Stored in Amazon RDS PostgreSQL; SLA reminders sent by an n8n workflow.',
    stage: 'demo',
  },
  {
    name: 'Document checks',
    today: 'Synthetic sample documents with pre-read fields; the checks themselves are real code.',
    production: 'Files in Amazon S3, read with Tesseract and Nova vision, then the same checks.',
    stage: 'demo',
  },
  {
    name: 'Dashboard',
    today: '30 days of sample history plus everything done in this session.',
    production: 'The same numbers, queried from the ticket and document tables.',
    stage: 'demo',
  },
  {
    name: 'Backend and data',
    today: 'FastAPI with health checks, a Bedrock client with model fallback, RDS PostgreSQL and S3.',
    production: 'Adds the chat, ticket, document and metrics endpoints.',
    stage: 'aws',
  },
  {
    name: 'Hosting and delivery',
    today: 'Docker and Caddy on AWS Lightsail with HTTPS. GitHub Actions tests every push and deploys green builds.',
    production: 'Same pipeline.',
    stage: 'aws',
  },
  {
    name: 'Monitoring',
    today: 'Structured logs and metrics in Amazon CloudWatch, with a dashboard.',
    production: 'Alarms on error rate, AI fallback rate and SLA breaches.',
    stage: 'aws',
  },
  {
    name: 'Workflow automation',
    today: 'Not built yet.',
    production: 'n8n for acknowledgement emails, SMS and overdue-ticket escalation.',
    stage: 'planned',
  },
]

export const SAFEGUARDS: readonly string[] = [
  'The AI never decides alone on something that matters: low confidence, complaints and doubtful documents go to a person.',
  'Every automatic decision shows its reason and the rule that fired, so staff can check it.',
  'Document checks catch mistakes and mismatches. They do not prove a document is genuine.',
  'Only synthetic documents are used. No real customer data is stored in this demo.',
  'Secrets live only in server environment files, never in the code or the browser.',
  'The app runs under its own AWS user with only the permissions it needs.',
]

export const SCALING: readonly string[] = [
  'The backend is stateless, so more containers can be added behind a load balancer when volume grows.',
  'RDS PostgreSQL and S3 grow without changes to the code.',
  'Each AI call has a cheaper fallback model, and simple questions never reach the model at all.',
  'New channels (WhatsApp, email) plug into the same assistant and the same ticket steps.',
]

export const NEXT_IDEA = {
  title: 'One idea for later: spot problems before customers call',
  text: 'When many customers ask about the same embassy or the same document in one day, the AI can alert the team and post a notice on the help centre, so the next hundred customers get the answer without asking.',
}
