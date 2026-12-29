# Integration design

![Integration flow diagram](flow.svg)

## Flow

    Telephony provider / text simulator
                |
        call event webhook
                v
          Calling agent
            /       \
     details         FAQ retrieval
        |                 |
   Detail agent       Local FAQ index
            \           /
             Decision agent
                  |
        PostgreSQL schedule + call response
                  |
        MongoDB transcript + decision
                  |
       Reply / human handoff queue

Cancellation can bypass detail retrieval when the key contains a clear cancellation. Invalid keys, no answer, contradictory replies, full slots, unknown prices and urgent cases go to human review. Opt-out is recorded and blocks further automated contact.

## Interfaces

The proposed provider posts a call-completed event containing visit_id, key and message to a webhook. The application validates the event and invokes the graph. The provider receives a reply or a handoff instruction. In production, the webhook would acknowledge promptly and queue slow work. The simulator calls the same graph directly.

The detail agent returns problem, landmark and preferred_slot as structured JSON. The decision agent checks the existing booking and available technician slots. The FAQ retriever supplies approved answers and returns no answer for unknown repair costs.

PostgreSQL owns customers, technicians, visits, the waiting list and call responses. The technician_schedule view exposes booked visits. A unique partial index protects active slots. A production transaction should lock or atomically reserve a slot and retry on a uniqueness conflict. The demo writes a snapshot in a transaction.

MongoDB holds the transcript, input and decision in call_transcripts. Human reviewers query decision.action for handoff cases. A production integration should track delivery state and reconcile database writes if either service is unavailable.

## Failure handling

| Failure | Behavior |
| --- | --- |
| Invalid key or no answer | Record the event and send for human review. |
| Ambiguous time or full slot | Keep the existing booking and request clarification. |
| Burning smell or other urgent phrase | Escalate for urgent human review. |
| Unknown price | Avoid inventing a quote and hand off. |
| Opt-out | Record the preference and stop automated contact. |
| Database unavailable | The optional adapter reports an error. A production queue should retry and reconcile. |
