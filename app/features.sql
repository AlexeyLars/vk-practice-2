INSERT INTO feature_v1 (run_id, vehicle, as_of, starts_15m, rentals_yesterday)
SELECT d.run_id, d.vehicle, %(tick)s::timestamptz,
       (SELECT count(*) FROM rental r
        WHERE r.run_id = d.run_id AND r.vehicle = d.vehicle
          AND r.started_at >= %(tick)s::timestamptz - interval '15 minutes'
          AND r.started_at < %(tick)s AND r.received_at <= %(tick)s),
       d.rentals
FROM daily d
WHERE d.run_id = %(run)s AND d.available_at <= %(tick)s
  AND d.business_date = (%(tick)s::timestamptz AT TIME ZONE 'UTC')::date - 1
ON CONFLICT DO NOTHING