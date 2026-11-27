"""
把 Open-Meteo 集合成员映射到 Polymarket 气温桶概率的参考实现。

这是策略文档里的映射管线示例，不是完整交易机器人，也不保证与结算完全对齐。

    from bucket_mapper import members_to_bucket_probs, fetch_ensemble_model

数据源必须是 Ensemble API，不是普通预报接口：
    https://ensemble-api.open-meteo.com/v1/ensemble

注意：
    - 桶起止必须按当天市场读取，下面的 25°C及以下 / 26–34°C / 35°C或以上 只是示例默认值
    - Wunderground 如何把小数收成整数尚未在历史结算上验证；这里暂用标准舍入
    - 成员字段名随单模型/多模型请求而变，必须自动识别
    - GFS 在该接口中的名称是 gfs_seamless，不是 gefs
    - 脚本使用资料中反复出现的 ZBAA 坐标 40.07735, 116.5967；另一份快照写过 40.0801, 116.6066
    - 确定性预报的抽样用纯 Python Box-Muller，不依赖 numpy
"""

from __future__ import annotations

import math
import random
from collections import OrderedDict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import httpx
except ImportError:  # pragma: no cover - 仅在真正请求接口时需要
    httpx = None

ENSEMBLE_API = "https://ensemble-api.open-meteo.com/v1/ensemble"
ZBAA_LAT = 40.07735
ZBAA_LON = 116.5967


def round_temp(temp: float) -> int:
    """标准舍入（≥X.5 进位）。这是未验证的工作假设，不是已证实的结算规则。"""
    return int(round(temp))


def bucket_name_for_temp(
    temp: float,
    integer_buckets: Sequence[int],
    low_catchall: str,
    high_catchall: str,
) -> str:
    rounded = round_temp(temp)
    bucket_min = min(integer_buckets)
    bucket_max = max(integer_buckets)
    if rounded < bucket_min:
        return low_catchall
    if rounded > bucket_max:
        return high_catchall
    return f"{rounded}°C"


def members_to_bucket_probs(
    members_max: Sequence[float],
    integer_buckets: Optional[Sequence[int]] = None,
    low_catchall: str = "25°C及以下",
    high_catchall: str = "35°C或以上",
) -> OrderedDict:
    """原始计数：每个成员的日最高温落入一个桶，再除以成员数。"""
    if integer_buckets is None:
        integer_buckets = list(range(26, 35))

    bucket_order = (
        [low_catchall]
        + [f"{t}°C" for t in integer_buckets]
        + [high_catchall]
    )
    if not members_max:
        return OrderedDict((b, 0.0) for b in bucket_order)

    counts = {b: 0 for b in bucket_order}
    for temp in members_max:
        bucket = bucket_name_for_temp(temp, integer_buckets, low_catchall, high_catchall)
        counts[bucket] += 1

    total = len(members_max)
    return OrderedDict((b, counts[b] / total) for b in bucket_order)


def _box_muller_normal(mu: float, sigma: float) -> float:
    u1 = random.random()
    u2 = random.random()
    # 避免 log(0)
    u1 = max(u1, 1e-12)
    z = math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)
    return mu + z * sigma


def deterministic_to_distribution(
    forecast_temp: float,
    std_est: float = 1.5,
    n_samples: int = 200,
    integer_buckets: Optional[Sequence[int]] = None,
    low_catchall: str = "25°C及以下",
    high_catchall: str = "35°C或以上",
) -> OrderedDict:
    """把单点预报铺成桶概率：从 N(forecast, std^2) 抽样后再映射。"""
    samples = [_box_muller_normal(forecast_temp, std_est) for _ in range(n_samples)]
    return members_to_bucket_probs(
        samples, integer_buckets, low_catchall, high_catchall
    )


def find_member_keys(hourly: Dict) -> List[str]:
    """自动识别集合成员键，兼容单模型与多模型命名。"""
    all_keys = [k for k in hourly.keys() if k.startswith("temperature_2m")]
    member_keys = [k for k in all_keys if "member" in k and "mean" not in k.lower()]
    return sorted(member_keys)


def fetch_ensemble_model(
    lat: float,
    lon: float,
    models: str,
    forecast_days: int = 3,
    target_date: Optional[str] = None,
) -> List[float]:
    """
    拉取某一个模型的成员，并取出目标日的日最高温列表。
    默认取返回序列中的「第二个完整日期」（通常是明天）；也可传入 YYYY-MM-DD。
    失败时返回空列表。
    """
    if httpx is None:
        raise RuntimeError("请求 Ensemble API 需要安装 httpx")

    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m",
        "models": models,
        "forecast_days": forecast_days,
        "timezone": "Asia/Shanghai",
    }
    try:
        resp = httpx.get(ENSEMBLE_API, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        print(f"[ensemble] {models}: {exc}")
        return []

    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return []

    member_keys = find_member_keys(hourly)
    if not member_keys:
        return []

    dates = sorted({t[:10] for t in times if "T" in t})
    if not dates:
        return []
    if target_date is None:
        target_date = dates[1] if len(dates) > 1 else dates[0]
    target_indices = [i for i, t in enumerate(times) if t.startswith(target_date)]
    if not target_indices:
        return []

    members_max: List[float] = []
    last_index = max(target_indices)
    for key in member_keys:
        values = hourly.get(key, [])
        if not values or len(values) <= last_index:
            continue
        day_temps = [values[i] for i in target_indices if values[i] is not None]
        if day_temps:
            members_max.append(max(day_temps))
    return members_max


def weighted_fusion(
    prob_dicts: Iterable[Tuple[OrderedDict, float]],
    bucket_order: Sequence[str],
) -> OrderedDict:
    """多套桶概率按权重融合。不同时次应先各自成分布，再传入这里。"""
    pairs = list(prob_dicts)
    if not pairs:
        return OrderedDict((b, 0.0) for b in bucket_order)

    total_w = sum(w for _, w in pairs)
    if total_w <= 0:
        return OrderedDict((b, 0.0) for b in bucket_order)

    merged = OrderedDict((b, 0.0) for b in bucket_order)
    for probs, weight in pairs:
        norm_w = weight / total_w
        for bucket in bucket_order:
            merged[bucket] += probs.get(bucket, 0.0) * norm_w
    return merged


def default_bucket_order(
    low_catchall: str = "25°C及以下",
    high_catchall: str = "35°C或以上",
    integer_buckets: Optional[Sequence[int]] = None,
) -> List[str]:
    if integer_buckets is None:
        integer_buckets = list(range(26, 35))
    return [low_catchall] + [f"{t}°C" for t in integer_buckets] + [high_catchall]


if __name__ == "__main__":
    print("Fetching ECMWF IFS ensemble...")
    ifs = fetch_ensemble_model(ZBAA_LAT, ZBAA_LON, "ecmwf_ifs025")
    print(f"  {len(ifs)} members")

    print("Fetching ECMWF AIFS ensemble...")
    aifs = fetch_ensemble_model(ZBAA_LAT, ZBAA_LON, "ecmwf_aifs025")
    print(f"  {len(aifs)} members")

    print("Fetching GFS ensemble...")
    gfs = fetch_ensemble_model(ZBAA_LAT, ZBAA_LON, "gfs_seamless")
    print(f"  {len(gfs)} members")

    bucket_order = default_bucket_order()
    # Open-Meteo 内部权重，再乘设计中的外部份额 0.50。
    # 若要加入 OpenWeatherMap / 和风，应各自先做成分布再按 0.30 / 0.20 并入。
    prob_dicts = []
    if ifs:
        prob_dicts.append((members_to_bucket_probs(ifs), 0.50 * 0.50))
    if aifs:
        prob_dicts.append((members_to_bucket_probs(aifs), 0.30 * 0.50))
    if gfs:
        prob_dicts.append((members_to_bucket_probs(gfs), 0.20 * 0.50))

    if not prob_dicts:
        print("No data available from any source.")
        raise SystemExit(1)

    fused = weighted_fusion(prob_dicts, bucket_order)
    top3 = sorted(fused.items(), key=lambda x: x[1], reverse=True)[:3]
    top3_names = {name for name, _ in top3}

    print("\nFused probabilities:")
    for bucket, prob in fused.items():
        bar = "█" * int(prob * 100)
        marker = " ← Top 3" if bucket in top3_names else ""
        print(f"  {bucket:12s}  {prob:6.1%}  {bar}{marker}")

    print(f"\nTop 3: {[name for name, _ in top3]}")
