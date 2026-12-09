// The words on the How it works page, kept apart from the layout.

export interface FlowStep {
  title: string
  text: string
}

export const REQUEST_FLOW: readonly FlowStep[] = [
  { title: 'Customer asks', text: 'In the chat on the help page.' },
  { title: 'AI reads it', text: 'Works out what they want and finds their reference.' },
  { title: 'Rules decide', text: 'Written rules choose the answer or the team. The AI never decides alone.' },
  {
    title: 'Answer or ticket',
    text: 'Simple questions are answered straight away. Anything else becomes a ticket with a team, priority and deadline, and the customer gets an email.',
  },
  { title: 'Staff finish it', text: 'Staff reply and resolve. The customer is emailed when it is resolved.' },
]

export const DOCUMENT_FLOW: readonly FlowStep[] = [
  {
    title: 'Upload',
    text: 'In the chat. Anyone can try it with just a name; customers can add their reference to link it to their case.',
  },
  {
    title: 'AI reads it',
    text: 'The printed page and the two code lines at the bottom, with how sure it is of each field.',
  },
  { title: 'Rules check it', text: 'Expiry, the name, and whether each field matches the code lines.' },
  {
    title: 'Result',
    text: 'For a case: all good moves it on; a problem opens a ticket. Staff see the image next to every field read.',
  },
]

export interface Part {
  name: string
  uses: string
}

export const PARTS: readonly Part[] = [
  {
    name: 'Chat AI',
    uses: 'Amazon Bedrock: Nova Lite understands, Nova Pro writes the reply. Ready-made replies if the AI fails.',
  },
  { name: 'Passport reading', uses: 'Amazon Bedrock (Nova Pro). Files stored in Amazon S3.' },
  { name: 'Tickets and cases', uses: 'Amazon RDS PostgreSQL.' },
  { name: 'Emails', uses: 'n8n sends "we got your request" and "your ticket is resolved".' },
  {
    name: 'Hosting',
    uses: 'Docker on AWS Lightsail with HTTPS. GitHub Actions tests every change before it goes live.',
  },
  {
    name: 'Monitoring',
    uses: 'Amazon CloudWatch dashboard: AI calls, failures, passport results and uploads, with alarms.',
  },
]

export const SAFEGUARDS: readonly string[] = [
  'The AI reads and writes; written rules make every decision.',
  'Complaints, doubtful documents and failed checks always go to a person.',
  'Document checks catch mistakes; they do not prove a document is genuine.',
  'Synthetic data only. Secrets stay on the server, and the app has only the AWS permissions it needs.',
]
