"""Optional persistence for a dedicated demo database."""
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


def save_postgres(report, dsn, run_id):
    import psycopg
    from psycopg.types.json import Jsonb

    zone = ZoneInfo("Asia/Kolkata")
    tomorrow = datetime.now(zone).date() + timedelta(days=1)
    schema = (Path(__file__).parent / "sql" / "schema.sql").read_text(encoding="utf-8")
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(schema)
            for tech in (1, 2, 3):
                cur.execute("INSERT INTO technicians(id,name) VALUES (%s,%s) "
                            "ON CONFLICT(id) DO UPDATE SET name=EXCLUDED.name",
                            (tech, f"Technician {tech}"))
            people = {v["id"]: v["customer"] for v in report["visits"]}
            people.update({w["id"]: w["customer"] for w in report["waiting"]})
            for cid, name in people.items():
                cur.execute("INSERT INTO customers(id,name,contact_allowed) VALUES (%s,%s,%s) "
                            "ON CONFLICT(id) DO UPDATE SET name=EXCLUDED.name, "
                            "contact_allowed=EXCLUDED.contact_allowed",
                            (cid, name, cid not in report["opted_out"]))
            # Reset only this demo's IDs before writing the current snapshot.
            cur.execute("UPDATE visits SET status='cancelled' WHERE id BETWEEN 1 AND 14")
            cur.execute("DELETE FROM waiting_list WHERE customer_id BETWEEN 1 AND 14")
            for v in report["visits"]:
                slot = datetime.combine(tomorrow, time.fromisoformat(v["slot"]), tzinfo=zone)
                cur.execute("INSERT INTO visits(id,customer_id,technician_id,slot_at,status) "
                            "VALUES (%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET "
                            "customer_id=EXCLUDED.customer_id, technician_id=EXCLUDED.technician_id, "
                            "slot_at=EXCLUDED.slot_at, status=EXCLUDED.status",
                            (v["id"], v["id"], v["technician"], slot, v["status"]))
            for position, w in enumerate(report["waiting"], 1):
                cur.execute("INSERT INTO waiting_list(customer_id,position) VALUES (%s,%s)",
                            (w["id"], position))
            for log in report["logs"]:
                cur.execute("INSERT INTO call_responses(run_id,visit_id,event,decision) "
                            "VALUES (%s,%s,%s,%s)",
                            (run_id, log["event"]["visit_id"], Jsonb(log["event"]), Jsonb(log["result"])))


def save_mongo(report, uri, run_id):
    from pymongo import MongoClient

    with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
        collection = client["repair_scheduling_demo"]["call_transcripts"]
        docs = [{"run_id": run_id, "visit_id": log["event"]["visit_id"],
                 "transcript": log["event"]["message"], "input": log["event"],
                 "decision": log["result"]} for log in report["logs"]]
        if docs:
            collection.insert_many(docs)
