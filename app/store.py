import json
import math
import os
from pathlib import Path

import psycopg
from redis import Redis

ROOT = Path(__file__).parent
VEHICLES = ('electric_car', 'kart', 'quad')
NAMES = ('starts_15m', 'rentals_yesterday')
cache = Redis.from_url(os.environ['REDIS_URL'], decode_responses=True)


def connect():
    return psycopg.connect(os.environ['DATABASE_URL'], autocommit=True)


def key(run, vehicle):
    return f'rentals:{run}:v1:{vehicle}'


def probability(model, values):
    scaled = [(x - m) / s for x, m, s in zip(values, model['mean'], model['scale'])]
    z = model['bias'] + sum(w * x for w, x in zip(model['weights'], scaled))
    return 1 / (1 + math.exp(-z))


def fit(rows):
    columns = list(zip(*(r[3:5] for r in rows)))
    means = [sum(c) / len(c) for c in columns]
    scales = [(sum((x-m)**2 for x in c) / len(c))**0.5 or 1 for c, m in zip(columns, means)]
    model = dict(mean=means, scale=scales, weights=[0.0, 0.0], bias=0.0, features=NAMES)
    for _ in range(120):
        grad = [0.0, 0.0]
        intercept = 0.0
        for row in rows:
            values, label = row[3:5], row[5]
            err = probability(model, values) - label
            intercept += err
            for j, x in enumerate(values):
                grad[j] += err * (x - means[j]) / scales[j]
        model['bias'] -= 0.2 * intercept / len(rows)
        for j in range(len(grad)):
            model['weights'][j] -= 0.2 * grad[j] / len(rows)
    return model


def publish(run, vehicle, as_of, values):
    snapshot = json.dumps(dict(version='v1', as_of=as_of.isoformat(), **dict(zip(NAMES, values))))
    script = """
    local old = redis.call('GET', KEYS[1])
    if old and cjson.decode(old).as_of >= ARGV[1] then return 0 end
    redis.call('SET', KEYS[1], ARGV[2])
    return 1
    """
    return cache.eval(script, 1, key(run, vehicle), as_of.isoformat(), snapshot)
