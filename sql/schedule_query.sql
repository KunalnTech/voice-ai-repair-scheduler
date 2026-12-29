-- Tomorrow in the business timezone, grouped by technician.
SELECT technician, customer, visit_id,
       slot_at AT TIME ZONE 'Asia/Kolkata' AS local_slot
FROM technician_schedule
WHERE slot_at >= ((now() AT TIME ZONE 'Asia/Kolkata')::date + 1)
                    AT TIME ZONE 'Asia/Kolkata'
  AND slot_at < ((now() AT TIME ZONE 'Asia/Kolkata')::date + 2)
                    AT TIME ZONE 'Asia/Kolkata'
ORDER BY technician, slot_at;
