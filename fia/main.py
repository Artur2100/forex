from datetime import datetime, timezone
from .config import SYMBOLS, SYMBOL_NUMBERS, MAX_FINAL_SIGNAL_AGE_MINUTES
from .market_agent import MarketAgent
from .technical_agent import TechnicalAgent
from .structure_agent import StructureAgent
from .news_agent import NewsAgent
from .macro_agent import MacroContextAgent
from .calendar_agent import EconomicCalendarAgent
from .correlation_agent import CorrelationAgent
from .risk_agent import RiskAgent
from .decision_agent import ChiefAnalyst
from .notifier import send_telegram
from .state import load_state, save_state
from .journal import load_journal, save_journal, add_alert, update_outcomes, summary as journal_summary
from .day_agent import run_day_agent
from .signal_freshness import signal_freshness_line, signal_age_minutes

def fmt_price(value):
    if value is None:
        return "n/a"
    return f"{value:.5f}" if abs(value) < 100 else f"{value:.2f}"

def main():
    market_agent, technical_agent = MarketAgent(), TechnicalAgent()
    structure_agent = StructureAgent()
    news_agent, macro_agent = NewsAgent(), MacroContextAgent()
    calendar_agent, correlation_agent = EconomicCalendarAgent(), CorrelationAgent()
    risk_agent, chief = RiskAgent(), ChiefAnalyst()
    state, journal = load_state(), load_journal()

    # Shared context is collected once, then passed into each per-pair decision.
    news = news_agent.analyze()
    calendar = calendar_agent.analyze()
    macro = macro_agent.analyze(news, calendar)
    symbol_results, decisions, diagnostics = {}, [], []

    for symbol, ticker in SYMBOLS.items():
        event_risk = calendar_agent.risk_for_symbol(symbol, calendar)
        frames, market_errors = market_agent.fetch(ticker)
        technical, technical_errors = technical_agent.analyze(frames) if frames else ({}, {})
        structure, structure_errors = structure_agent.analyze(frames) if frames else ({}, {})
        symbol_results[symbol] = {"technical": technical, "frames": frames, "structure": structure}
        decision = chief.decide(symbol, technical, news, macro, None, risk_agent,
                                event_risk, structure=structure)
        decisions.append(decision)
        if market_errors or technical_errors or structure_errors or decision["status"] not in ("TECHNICAL_PREALERT", "FINAL_SIGNAL"):
            details = "; ".join(market_errors + list(technical_errors.values()) + list(structure_errors.values()))
            diagnostics.append(f"• {symbol}: {decision['status']} — {decision.get('reason', details or 'No confirmed setup')}")

    # Portfolio-level correlation runs after all candidate setups are known and before any alert is emitted.
    correlation = correlation_agent.analyze(symbol_results, decisions)
    if correlation.get("status") == "OK":
        diagnostics.extend(
            f"• {symbol}: CORRELATION_BLOCK — same-direction exposure overlaps another candidate"
            for symbol in correlation.get("filtered", [])
        )
    else:
        diagnostics.append(f"• Correlation filter: {correlation.get('status')} — {correlation.get('note', 'insufficient synchronized history')}")
    day_decisions = run_day_agent(
        SYMBOLS, {s: v["technical"] for s, v in symbol_results.items()},
        calendar_agent, calendar, news,
    )

    frames_by_symbol = {s: v["frames"] for s, v in symbol_results.items()}
    journal = update_outcomes(journal, frames_by_symbol)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    messages = []
    eligible = {"TECHNICAL_PREALERT", "FINAL_SIGNAL"}
    for decision in decisions:
        if decision["status"] not in eligible:
            continue
        symbol, h1 = decision["symbol"], decision["h1"]
        age_minutes = signal_age_minutes(h1["bar_time"], 60)
        if age_minutes > MAX_FINAL_SIGNAL_AGE_MINUTES:
            diagnostics.append(
                f"• {symbol}: STALE_SIGNAL_SUPPRESSED — источник старше {MAX_FINAL_SIGNAL_AGE_MINUTES} мин ({age_minutes} мин)"
            )
            continue
        key = f"{symbol}|{decision['direction']}|{h1['bar_time']}"
        signal_key = ("FINAL|" if decision["status"] == "FINAL_SIGNAL" else "PRE|") + key
        if signal_key not in state.get("sent", []):
            state.setdefault("sent", []).append(signal_key)
            levels = decision["levels"]
            side = "BUY" if decision["direction"] == "LONG" else "SELL"
            heading = "📣 ТОРГОВЫЙ СИГНАЛ" if decision["status"] == "FINAL_SIGNAL" else "👀 ПРЕДВАРИТЕЛЬНОЕ НАБЛЮДЕНИЕ"
            strategy = "TREND FOLLOWING" if decision["setup_type"] == "TREND_FOLLOWING" else "CONFIRMED REVERSAL"
            structure = decision["structure"]
            h4s, h1s = structure["H4"], structure["H1"]
            freshness = signal_freshness_line(h1["bar_time"], 60)
            msg = (
                f"{heading}\n{symbol} · {side}\nСтратегия: {strategy}\n"
                f"Entry: {fmt_price(levels['entry_reference'])}\n"
                f"Stop Loss: {fmt_price(levels['stop_loss'])}\n"
                f"Take Profit: {fmt_price(levels['take_profit'])}\n"
                f"R:R 1:{levels['rr_target']:.2f} · риск до {levels['risk_pct_reference']:.1f}%\n"
                f"Score: {decision['quality_score']}/100\n"
                f"Структура H4: {h4s.get('break_type') or '—'} · H1: {h1s.get('break_type') or '—'}\n"
                f"Ретест H1: {'да' if h1s.get('retest_confirmed') else 'нет'}\n{freshness}\n"
                "Котировка внешнего источника, не MT5. Перед входом сверь цену/спред у брокера; "
                "объём рассчитай так, чтобы риск по SL не превышал 1% депозита. Исполнение вручную.\n"
                f"{SYMBOL_NUMBERS[symbol]}"
            )
            messages.append(msg)
        add_alert(journal, decision)

    save_journal(journal)
    state["sent"] = state.get("sent", [])[-1000:]
    save_state(state)
    stats = journal_summary(journal)
    wr = "н/д" if stats["win_rate_pct"] is None else f"{stats['win_rate_pct']:.1f}%"
    blocked = sum(d["status"] in ("EVENT_RISK_BLOCK", "MACRO_NEWS_BLOCK", "CORRELATION_BLOCK") for d in decisions)
    final_count = sum(d["status"] == "FINAL_SIGNAL" for d in decisions)
    trend_count = sum(d.get("setup_type") == "TREND_FOLLOWING" and d["status"] in eligible for d in decisions)
    reversal_count = sum(d.get("setup_type") == "CONFIRMED_REVERSAL" and d["status"] in eligible for d in decisions)
    digest = (
        f"Скан {now}\nПар: {len(SYMBOLS)} | финальных условий: {final_count} | Trend: {trend_count} | Reversal: {reversal_count}\n"
        f"Новых уведомлений: {len(messages)} | заблокировано фильтрами: {blocked}\n"
        f"Корреляция: {correlation.get('status')} | исключено пар: {len(correlation.get('filtered', []))}\n"
        f"Журнал: {stats['total_alerts']} | открыто: {stats['open']} | TP: {stats['wins']} | SL: {stats['losses']} | WR: {wr}"
    )
    if diagnostics:
        digest += "\n\nДиагностика:\n" + "\n".join(diagnostics[:10])
    digest += "\n\n" + calendar_agent.upcoming_summary(calendar)
    headlines = news.get("items", [])[:6]
    if headlines:
        digest += "\n\nНовости (приоритетные):\n" + "\n".join(
            f"• [{item['impact']}] {item['title']} ({item['source']})" for item in headlines
        )
    digest += (
        f"\n\nНовостной охват RSS: HIGH {news.get('high_impact_count', 0)} | MEDIUM {news.get('medium_impact_count', 0)}"
        f" | ошибок RSS: {len(news.get('errors', []))}\nМакроконтекст: {macro.get('status')} — {macro.get('conclusion')}"
    )
    if calendar.get("ready"):
        digest += f"\nИсточник календаря: {calendar.get('provider', 'unknown')}."
        if calendar.get("coverage_warning"):
            digest += f"\n⚠️ {calendar['coverage_warning']}"
        if calendar.get("errors"):
            digest += "\nПервичный источник недоступен: " + "; ".join(calendar["errors"][:1])
    else:
        digest += "\nКалендарь недоступен во всех источниках: новые финальные сигналы заблокированы."
    digest += "\nВремя событий указано в UTC. RSS — дополнительный новостной фильтр, не замена календарю."
    print(digest)
    send_telegram(digest[:3900])
    for msg in messages:
        send_telegram(msg[:3900])
        print("Telegram signal delivered with freshness line:", next(
            (line for line in msg.splitlines() if line.startswith("Актуальность:")), "MISSING"
        ))

if __name__ == "__main__":
    main()
