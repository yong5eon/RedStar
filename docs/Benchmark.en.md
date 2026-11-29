# WSGI and ASGI performance measurement

[← Guide contents](./README.en.md) · [한국어](./Benchmark.md)

This benchmark calls WSGI and ASGI applications directly, without an HTTP server or sockets. Use it to compare request processing under the same conditions before and after route-count or code changes. It does not measure network throughput or concurrent server performance.

## Running

[Install the repository source for development](./Packaging.en.md#when-you-want-to-modify-the-source-code) in your Python environment, then run from the repository root:

```shell
python scripts/comps/wsgi.py
```

By default, each scenario warms up for 1,000 requests and measures 10,000 requests in each of 3 rounds. For a quick functional check use `python scripts/comps/wsgi.py --warmup 2 --iterations 5 --rounds 1`, but do not use such small samples for performance comparisons. All three options accept positive integers. If Flask, Falcon, FastAPI, or Litestar is installed in the same environment, it is included in the same route scenarios; otherwise it is marked `skipped`. Install them separately only when you want the comparisons:

```shell
python -m pip install flask falcon fastapi litestar
```

None is a required RedStar dependency.

## Measurement and interpretation

- Each framework measures one static route, the first and last of 200 and 1,000 static routes, and a parameterized route in a separate app. Each request is a bodyless `GET` and returns `ok`.
- Pure WSGI and pure ASGI are minimal applications written in this script to match their respective interfaces, not complete servers or frameworks provided by Python. Both return `ok` without routing and serve as baselines for their respective WSGI and ASGI call paths. Framework internals differ; do not treat these results as an absolute ranking of equivalent functionality.
- RedStar, Flask, and Falcon are called directly through WSGI; FastAPI and Litestar are called directly through ASGI on an event loop. There is no adapter or actual server, and call paths and measurement overhead differ. ASGI requests are sequential, not concurrent, and lifespan events are not run.
- Registration, startup, and shutdown are outside the measurement. Each request includes preparation of the WSGI environment or ASGI scope, response collection, and status and body validation. A failed response or incorrect body stops the benchmark.
- `µs/request` is the median of the per-request mean times across rounds; `req/s` is the reciprocal of that median. Logging is disabled and the requests are warmed up before measurement.
- Output includes the Python version, OS, and repetition settings. When sharing results or comparing changes, also record the framework versions, code version, and execution environment, and use the same conditions. Results vary by environment and load.

## Measurement results

Python was 3.15.2. RedStar was measured from the working tree based on `bc7c036`, with Flask 3.1.3, Falcon 4.4.0, FastAPI 0.165.0, and Litestar 2.25.0. Each value is the median per-request mean of three rounds of 10,000 requests after 1,000 warmup requests, in `µs/request`.

![WSGI and ASGI baselines without routing, one static route, and the last of 1,000 routes](./Benchmark.en.svg)

| Framework | 1 route | 200 first | 200 last | 1,000 first | 1,000 last | Parameter |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| RedStar (WSGI) | 20.56 | 19.68 | 19.78 | 20.20 | 20.19 | 20.97 |
| Flask (WSGI) | 31.76 | 31.40 | 31.98 | 31.64 | 31.82 | 34.55 |
| Falcon (WSGI) | 2.97 | 2.97 | 4.35 | 2.92 | 10.48 | 2.99 |
| FastAPI (ASGI) | 26.22 | 26.16 | 105.29 | 26.08 | 416.18 | 32.87 |
| Litestar (ASGI) | 12.33 | 12.05 | 12.03 | 12.15 | 12.13 | 14.68 |

The baselines without routing were 0.46 `µs/request` for pure WSGI and 1.04 for pure ASGI. The graph shows two route scenarios; see the table for the full results. This is a single run in this environment, not a measure of server or network performance. In particular, WSGI and ASGI have different call paths and measurement overhead.

### What the results show

- In this run, RedStar took 19.68µs and 19.78µs for the first and last of 200 routes, and 20.20µs and 20.19µs for the first and last of 1,000. Under these conditions, request processing times were similar across the measured route counts and positions.
- FastAPI took 26.16µs and 26.08µs for the first route with 200 and 1,000 routes, respectively, while the last route increased from 105.29µs to 416.18µs. The difference appeared for later-registered routes in this run; it does not mean every request became slower as routes were added.
- For a WSGI application with many routes where processing time across route positions matters, this result provides one reason to consider RedStar. However, Falcon and Litestar recorded lower times than RedStar in the same run, so this does not mean RedStar is fastest in every situation.

These numbers include request and response processing and measurement overhead as well as routing. They cannot establish routing as the sole cause of the differences or be generalized to actual server performance. Consider the features you need and measurements in your own environment when choosing a framework.
