import csv
import json
import random
from datetime import datetime, timedelta, timezone
from urllib.request import urlopen
from uuid import uuid4

from store import NAMES, ROOT, VEHICLES, cache, connect, fit, key, probability, publish

BEGIN = datetime(2001, 9, 12, 9, tzinfo=timezone.utc)
MINUTE = timedelta(minutes=1)
FEATURES = (ROOT / 'features.sql').read_text()
TRAINING = (ROOT / 'training.sql').read_text()


def tickets():
    rng = random.Random(42)
    messages = []
    for m in range(125):
        for i, vehicle in enumerate(VEHICLES):
            busy = (m + i * 12) % 55 < 15
            if rng.random() < (0.36 if busy else 0.022):
                start = BEGIN + m * MINUTE + timedelta(seconds=rng.randrange(1, 45))
                delay = rng.choice([0, 2, 8, 21, 90, 150])
                messages.append((f'{vehicle}-{m}', vehicle, start, start + timedelta(seconds=delay)))
    late = BEGIN + 9 * MINUTE + timedelta(seconds=50)
    messages.append(('delayed-kart', 'kart', late, late + 4 * MINUTE))
    original = messages[0]
    messages.append((*original[:3], original[3] + MINUTE))
    return sorted(messages, key=lambda r: r[3])


def historical(conn, run, first, last, cutoff):
    offset = timedelta(seconds=30)
    return conn.execute(TRAINING, dict(run=run, first=BEGIN+first*MINUTE+offset,
                        last=BEGIN+last*MINUTE+offset, cutoff=cutoff)).fetchall()


def run_demo():
    run = str(uuid4())
    messages = tickets()
    predictions = {}
    cursor = 0
    expected_late = {}
    with connect() as conn:
        with (ROOT / 'data/daily.csv').open() as source:
            for row in csv.DictReader(source):
                conn.execute('INSERT INTO daily VALUES (%s,%s,%s,%s,%s)',
                             (run, row['vehicle'], row['business_date'], row['available_at'], row['rentals']))
        for m in range(131):
            tick = BEGIN + m * MINUTE
            with conn.transaction():
                while cursor < len(messages) and messages[cursor][3] <= tick:
                    conn.execute('INSERT INTO rental VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                                 (run, *messages[cursor]))
                    cursor += 1
                conn.execute(FEATURES, dict(tick=tick, run=run))
            rows = conn.execute('SELECT vehicle, as_of, starts_15m, rentals_yesterday '
                                'FROM feature_v1 WHERE run_id=%s AND as_of=%s', (run, tick)).fetchall()
            assert len(rows) == len(VEHICLES)
            for vehicle, as_of, recent, daily in rows:
                publish(run, vehicle, as_of, [recent, daily])
                if vehicle == 'kart' and m in (10, 14):
                    expected_late[m] = recent
            if m == 80:
                training = historical(conn, run, 0, 60, tick)
                assert len(training) == 61 * len(VEHICLES) and {r[5] for r in training} == {0, 1}
                model = fit(training)
                cache.set(key(run, 'model'), json.dumps(model))
            if 81 <= m <= 105:
                for vehicle in VEHICLES:
                    with urlopen(f'http://localhost:8000/predict/{run}/{vehicle}', timeout=5) as response:
                        predictions[(m, vehicle)] = json.load(response)
        replay = historical(conn, run, 81, 105, tick)
        assert len(replay) == len(predictions) == 75
        error = 0.0
        for vehicle, decision, as_of, recent, daily, label in replay:
            minute = (decision - BEGIN) // MINUTE
            pred = predictions[minute, vehicle]
            assert as_of <= decision and pred['features'] == dict(
                version='v1', as_of=as_of.isoformat(), starts_15m=recent, rentals_yesterday=daily)
            assert abs(probability(model, [recent, daily]) - pred['probability']) < 1e-12
            error += (pred['probability'] - label)**2
        unique, = conn.execute('SELECT count(*) FROM rental WHERE run_id=%s', (run,)).fetchone()
        assert cursor == len(messages) and len(messages) - unique == 1
        late_proof = []
        for m in (10, 14):
            t = BEGIN + m * MINUTE
            known, all_events, visible = conn.execute(
                "SELECT count(*) FILTER (WHERE received_at <= %s), count(*), "
                "count(*) FILTER (WHERE received_at <= %s AND event_id='delayed-kart') "
                "FROM rental WHERE run_id=%s AND vehicle='kart' AND started_at >= %s AND started_at < %s",
                (t, t, run, t-15*MINUTE, t)).fetchone()
            assert known == expected_late[m] and visible == int(m == 14)
            if m == 10:
                assert all_events > known
            late_proof.append(dict(at=t.isoformat(), known=known, hindsight=all_events,
                                   delayed_ticket_visible=bool(visible)))
        before = cache.get(key(run, 'kart'))
        assert publish(run, 'kart', BEGIN, [0, 31]) == 0 and cache.get(key(run, 'kart')) == before
        snapshots, = conn.execute('SELECT count(*) FROM feature_v1 WHERE run_id=%s', (run,)).fetchone()
        sample = predictions[81, 'kart']
        print(json.dumps(dict(run_id=run, input_messages=len(messages), unique_rentals=unique,
              daily_rows=len(VEHICLES), snapshots=snapshots, train_rows=len(training),
              train_positives=sum(r[5] for r in training), held_out=len(replay),
              matched_vectors=len(replay), matched_probabilities=len(replay), duplicates=len(messages)-unique,
              stale_update_rejected=True, late_check=late_proof, sample_prediction=sample,
              sample_decision=(BEGIN+81*MINUTE+timedelta(seconds=30)).isoformat(),
              model=model, brier_score=round(error/len(replay), 5)), indent=2))


if __name__ == '__main__':
    run_demo()
