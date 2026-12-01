# Shenzhen Benchmark Samples

Store versioned metadata, anonymized O/D pairs, and sanitized reference fixtures for the ~10 Shenzhen validation routes here (flat, long climb, rolling, bridge/tunnel, hairpins, parallel roads, loop/out-and-back).

Rules:
- Split routes explicitly into `tuning` and `holdout` sets.
- Record data source, date, direction, and privacy redaction status.
- Never commit raw private GPS traces that reveal home/work locations.
