# Shared chat tickets

Chat ticket writes use the existing RDS database and IAM access. The ticket write is awaited for up to approximately two seconds. Failure returns a usable chat response without a ticket number or an acknowledgement email. An ambiguous commit timeout may leave a row in the database, but a later explicit request in the same chat recovers that row through its unique chat-session ID.

Acknowledgements are scheduled only after a confirmed ticket commit. The background sender claims delivery in the database, calls n8n, and records the confirmed result. A failed or ambiguous email attempt is not retried automatically. Customer contact details remain out of application logs. Ticket history stores the masked recipient only.

The staff console and ticket endpoints remain open for this demo, as requested. The customer chat displays “This is a demo. Please don't enter real personal information.” All ticket API string fields, including conversation/history and validation errors, are protected against returning full email addresses. The console polls shared tickets every five seconds. Reassignment, resolution and recorded staff replies are saved to the database. Recorded replies retain the existing simulated-delivery behaviour.

Reset restores browser sample data and reloads shared tickets. It never deletes database records. Deadline simulation and automatic overdue escalation remain local browser overlays. Local-only generated tickets use a `demo-` prefix so phone/upload simulations cannot collide with database ticket numbers. Existing static sample numbers remain the same.

## Schema approval and application

Keep `N8N_ACK_WEBHOOK_URL` empty during rollout. Enable it only after the approved schema migration, the new backend/frontend deployment and both n8n workflow updates are ready, so each acknowledgement includes a saved ticket number. Recreate the backend after changing that setting.

The schema has not been applied to RDS as part of this change. After explicit approval, and once the new backend image is available, run this from the server checkout:

```sh
cd /home/ubuntu/bvs-contact-centre-ai
docker compose exec -T backend python -m app.cases.migrate
```

This command applies the schema in one transaction and does not run the customer/application seed. Reapplying it preserves records and keeps ticket numbering above both the static sample maximum of 1041 and all existing numeric database ticket numbers.

Added ticket columns are `chat_session_id`, `subject`, `customer_name`, `why`, `next_action`, `conversation`, `updated_at` and `acknowledgement_state`. `due_at` becomes nullable for resolved/waiting tickets. `ticket_events.event_key` supports idempotent opening and acknowledgement history. Unique indexes protect chat-session and event keys. A `ticket_number_seq` sequence allocates shared numbers. The migration also preserves the legacy applications `opened_on` column on reapplication.

## n8n changes, both local and AWS

Keep the existing Header Auth and SMTP credentials. In **BVS acknowledgement email → Send acknowledgement**, keep plain text and replace the Text expression with:

```javascript
{{ `Hi ${$json.body.first_name},
Thanks for contacting BVS Global. We've received your request about ${$json.body.topic}.
Your ticket number is #${$json.body.ticket_number}.
Our ${$json.body.team} will contact you within ${$json.body.reply_time}.
Please don't reply to this email.` }}
```

The backend adds `ticket_number` to the existing JSON fields. Keep **Email accepted** returning HTTP 200 with `{"success":true}` and **Email failed** returning HTTP 502 with `{"success":false}`. The sender records “sent” only after a successful HTTP response containing `success: true`.

Save and publish/activate each workflow. The portable `workflows/bvs-acknowledgement.json` already includes the updated expression. Updating the existing node avoids duplicate webhook registrations. No Gmail password or webhook-secret change is needed for this update.

After schema approval and application, use a fresh synthetic chat with an authorised test inbox, open a ticket, and check the same number in the customer chat, staff console on another browser, email and ticket history. Reassign and resolve it from the staff console, then refresh the other browser. Use Reset demo and confirm the shared ticket still appears.
