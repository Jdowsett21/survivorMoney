# Data contract

Each symbol uses `data/SYMBOL.csv`:

```csv
timestamp,open,high,low,close,volume
2020-01-02T21:00:00+00:00,100,102,99,101,1000000
```

Timestamps represent **bar availability**, not the start of the session. Use completed daily sessions, ascending and unique. Prices must be finite and positive; volume nonnegative. Intraday bars and timezone-naive dates are rejected. Corporate action adjustments must be consistent across OHLC and documented.

`data/SYMBOL.meta.json` accompanies the file:

```json
{
  "source": "provider and dataset identifier",
  "retrieved_at": "2026-12-05T22:00:00+00:00",
  "sha256": "SHA256 OF THE EXACT CSV BYTES",
  "point_in_time": false,
  "includes_delisted": false,
  "adjustment": "document your adjustment method",
  "synthetic": false,
  "evidence": "path or URL to licensing, membership and corporate-action audit"
}
```

The `point_in_time` and `includes_delisted` flags are **operator attestations**, not automatic verification. Only set them after auditing when symbols were eligible, delisting coverage and publication timing. A current watchlist inherently has selection bias. This implementation does not supply a historical index-membership/delisting database or a dynamic universe evaluator. For single instruments, independently document why eligibility was knowable at the start. The checker verifies shape and checksum; it cannot prove a vendor claim.

Use a licensed dataset with at least five calendar years and at least 1,200 daily observations, including the configured stress years. A fetched Alpaca IEX dataset is useful for development but remains unqualified because it cannot establish these attestations. Survivors are tied to the exact checksum tested; updated data must be tested again.
