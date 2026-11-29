WITH decisions AS (
  SELECT d.vehicle, p AS decision_at
  FROM daily d CROSS JOIN generate_series(
    %(first)s::timestamptz, %(last)s::timestamptz, interval '1 minute'
  ) p
  WHERE d.run_id = %(run)s
)
SELECT d.vehicle, d.decision_at, f.as_of, f.starts_15m, f.rentals_yesterday,
       EXISTS (
         SELECT 1 FROM rental r WHERE r.run_id = %(run)s AND r.vehicle = d.vehicle
           AND r.started_at > d.decision_at
           AND r.started_at <= d.decision_at + interval '15 minutes'
           AND r.received_at <= %(cutoff)s
       )::int AS label
FROM decisions d
JOIN LATERAL (
  SELECT * FROM feature_v1
  WHERE run_id = %(run)s AND vehicle = d.vehicle AND as_of <= d.decision_at
  ORDER BY as_of DESC LIMIT 1
) f ON true
WHERE d.decision_at + interval '15 minutes' + interval '4 minutes' <= %(cutoff)s
ORDER BY d.decision_at, d.vehicle
