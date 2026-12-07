from datetime import datetime, timedelta, timezone


def signal_age_minutes(bar_time, timeframe_minutes, now=None):
    """Return elapsed whole minutes since the source candle closed."""
    stamp = datetime.fromisoformat(str(bar_time).replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    else:
        stamp = stamp.astimezone(timezone.utc)
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    else:
        current = current.astimezone(timezone.utc)
    closed_at = stamp + timedelta(minutes=timeframe_minutes)
    return max(0, int((current - closed_at).total_seconds() // 60))


def signal_freshness_line(bar_time, timeframe_minutes, now=None):
    """Describe elapsed time since the signal's source candle closed."""
    age_minutes = signal_age_minutes(bar_time, timeframe_minutes, now)
    if age_minutes <= 5:
        status = "🟢 СВЕЖИЙ"
    elif age_minutes <= 15:
        status = "🟡 ДОПУСТИМЫЙ"
    elif age_minutes <= 30:
        status = "🟠 УСТАРЕВАЕТ"
    else:
        status = "🔴 УСТАРЕВШИЙ"

    if age_minutes < 60:
        age_text = f"{age_minutes} мин"
    else:
        hours, minutes = divmod(age_minutes, 60)
        age_text = f"{hours} ч {minutes} мин" if minutes else f"{hours} ч"
    return f"Актуальность: {status} · {age_text}"
