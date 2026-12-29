// Example document and query for mongosh. Run against a dedicated demo database.
use repair_scheduling_demo
// Find cases requiring a human.
db.call_transcripts.find(
  { "decision.action": "handoff" },
  { visit_id: 1, transcript: 1, "decision.reason": 1, "decision.action": 1 }
)
// Example shape (illustrative, not an insert).
// { run_id: "example", visit_id: 6, transcript: "There is a burning smell",
//   input: { visit_id: 6, key: "1", message: "There is a burning smell" },
//   decision: { action: "handoff", reason: "Possible appliance hazard requires urgent human review." } }
