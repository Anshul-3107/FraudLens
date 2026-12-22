"""Past-only behavioral features for the offline USD card experiment."""
from bisect import bisect_left, bisect_right, insort
from collections import Counter, defaultdict, deque

import numpy as np
import pandas as pd


NAMES = ["mean_amount_7d", "merchant_share", "spend_acceleration",
         "hour_share", "txn_count_10m", "category_amount_ratio",
         "amount_percentile", "merchant_days_since", "amount_cv"]
DAY = 86400


def build(frame):
    """Return rows aligned to input, with all events at the query time excluded."""
    cols = ["cc_num", "trans_date_trans_time", "amt", "merchant", "category"]
    data = frame[cols].reset_index(drop=True)
    if data.isna().any().any() or not np.isfinite(data.amt).all() or (data.amt <= 0).any():
        raise ValueError("Incomplete history or invalid amount")
    data = data.sort_values(["cc_num", "trans_date_trans_time"], kind="stable")
    out = np.empty((len(data), len(NAMES)), dtype=np.float32)
    for _, group in data.groupby("cc_num", sort=False):
        times = group.trans_date_trans_time.to_numpy(dtype="datetime64[ns]").astype("int64")
        hours = group.trans_date_trans_time.dt.hour.tolist()
        events = list(zip(times.tolist(), group.amt.tolist(), group.merchant.tolist(),
                          group.category.tolist(), hours))
        windows = [(seconds * 10**9, deque()) for seconds in (600, DAY, 7 * DAY)]
        sums = [0., 0., 0.]
        merchants, categories, hour_counts = Counter(), Counter(), Counter()
        category_sum = defaultdict(float)
        last, ordered = {}, []
        total = squares = n = 0
        for row, (t, amount, merchant, cat, hour) in zip(group.index, events):
            while events[n][0] < t:
                prev, value, shop, kind, h = events[n]
                n += 1
                total += value
                squares += value * value
                insort(ordered, value)
                merchants[shop] += 1
                last[shop] = prev
                categories[kind] += 1
                category_sum[kind] += value
                hour_counts[h] += 1
                for j, (_, queue) in enumerate(windows):
                    queue.append((prev, value))
                    sums[j] += value
            for j, (width, queue) in enumerate(windows):
                while queue and queue[0][0] < t - width:
                    sums[j] -= queue.popleft()[1]
                if not queue:
                    sums[j] = 0.
            week = len(windows[2][1])
            mean = total / n if n else 0.
            # Smoothed log ratio of last day spend to daily spend in preceding six days.
            acceleration = np.log1p(sums[1]) - np.log1p(max(0., sums[2] - sums[1]) / 6)
            out[row] = (
                sums[2] / week if week else 0.,
                merchants[merchant] / max(n, 1),
                acceleration,
                hour_counts[hour] / max(n, 1),
                len(windows[0][1]),
                amount / max(1., category_sum[cat] / categories[cat]) if categories[cat] >= 5 else 1.,
                (bisect_left(ordered, amount) + bisect_right(ordered, amount)) / (2*n) if n else .5,
                (t - last[merchant]) / (DAY * 10**9) if merchant in last else -1.,
                max(0., squares/n - mean**2)**.5 / max(1., mean) if n >= 5 else 0.,
            )
    if not np.isfinite(out).all():
        raise ValueError("Non-finite advanced features")
    return pd.DataFrame(out, columns=NAMES, index=frame.index)


def live(history, occurred_at, amount, merchant, category, context=None):
    """One USD event, using the same sorted, strictly prior rows as the base features."""
    n = len(history)
    week = day = category_sum = total = squares = 0.
    week_count = burst = merchant_count = same_hour = category_count = rank = 0
    recency = -1.
    for value, when, shop, kind in history:
        age = (occurred_at - when).total_seconds()
        if age <= 0:
            raise ValueError("Expected only earlier transactions")
        value = float(value)
        if age <= 7 * DAY:
            week += value
            week_count += 1
            if age <= DAY:
                day += value
                burst += int(age <= 600)
        if shop == merchant:
            merchant_count += 1
            recency = age / DAY
        if kind == category:
            category_count += 1
            category_sum += value
        same_hour += int(when.hour == occurred_at.hour)
        rank += int(value < amount) + int(value <= amount)
        total += value
        squares += value * value
    mean = total / n if n else 0.
    if context is not None:
        context.update(count=n, mean=mean, week_count=week_count, day_total=day,
                       prior_daily=max(0., week-day)/6, merchant_count=merchant_count,
                       same_hour=same_hour, category_count=category_count,
                       category_mean=category_sum/category_count if category_count else 0.)
    values = np.asarray([
        week / week_count if week_count else 0.,
        merchant_count / max(n, 1),
        np.log1p(day) - np.log1p(max(0., week - day) / 6),
        same_hour / max(n, 1),
        burst,
        amount / max(1., category_sum / category_count) if category_count >= 5 else 1.,
        rank / (2*n) if n else .5,
        recency,
        max(0., squares/n - mean**2)**.5 / max(1., mean) if n >= 5 else 0.,
    ], dtype=np.float32)
    if not np.isfinite(values).all():
        raise ValueError("Non-finite advanced features")
    return dict(zip(NAMES, values.tolist(), strict=True))


if __name__ == "__main__":
    from config import FEATURES_PARQUET, PROCESSED
    CACHE = PROCESSED / "advanced_train.parquet"
    raw = pd.read_parquet(FEATURES_PARQUET, filters=[("split", "==", "train")],
                          columns=["trans_num", "cc_num", "trans_date_trans_time", "amt", "merchant", "category"])
    features = build(raw)
    features["trans_num"] = raw.trans_num
    features.to_parquet(CACHE, index=False)
    print(len(features), "rows written to", CACHE)
    print(features[NAMES].agg(["min", "max", "mean"]).T)
