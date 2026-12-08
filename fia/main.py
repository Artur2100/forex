from datetime import datetime, timezone
from .config import SYMBOLS, SYMBOL_NUMBERS, RISK_PER_TRADE_PCT, ACCOUNT_BALANCE_RUB, DEFAULT_SLIPPAGE_PIPS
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
from .journal import load_journal, save_journal, add_alert, update_outcomes, can_alert, summary as journal_summary
from .day_agent import run_day_agent
from .signal_freshness import signal_freshness_line
from .execution_costs import execution_reference, calculate_rub_risk


def fmt_price(value):
    return "n/a" if value is None else (f"{value:.5f}" if abs(value) < 100 else f"{value:.2f}")


def main():
    market_agent, technical_agent = MarketAgent(), TechnicalAgent()
    structure_agent = StructureAgent()
    news_agent, macro_agent = NewsAgent(), MacroContextAgent()
    calendar_agent, correlation_agent = EconomicCalendarAgent(), CorrelationAgent()
    risk_agent, chief = RiskAgent(), ChiefAnalyst()
    state, journal = load_state(), load_journal()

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
                                event_risk, structure=structure, frames=frames)
        decisions.append(decision)
        if market_errors or technical_errors or structure_errors or decision["status"] not in ("TECHNICAL_PREALERT", "FINAL_SIGNAL"):
            details = "; ".join(market_errors + list(technical_errors.values()) + list(structure_errors.values()))
            diagnostics.append(f"• {symbol}: {decision['status']} — {decision.get('reason', details or 'No confirmed setup')}")

    correlation = correlation_agent.analyze(symbol_results, decisions)
    if correlation.get("status") == "OK":
        diagnostics.extend(f"• {s}: CORRELATION_BLOCK — overlapping exposure" for s in correlation.get("filtered", []))
    else:
        diagnostics.append(f"• Correlation filter: {correlation.get('status')} — {correlation.get('note', 'insufficient synchronized history')}")
    run_day_agent(SYMBOLS, {s: v["technical"] for s, v in symbol_results.items()},
                  calendar_agent, calendar, news)

    frames_by_symbol = {s: v["frames"] for s, v in symbol_results.items()}
    journal = update_outcomes(journal, frames_by_symbol)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    messages = []
    eligible = {"TECHNICAL_PREALERT", "FINAL_SIGNAL"}
    for decision in decisions:
        if decision["status"] not in eligible:
            continue
        symbol, h1 = decision["symbol"], decision["h1"]
        # Conservative exposure control: one unresolved alert per pair, plus a short
        # cooldown after an SL. This prevents hourly re-entry into the same chop.
        if not can_alert(journal, symbol):
            diagnostics.append(f"• {symbol}: REENTRY_COOLDOWN — active alert or recent SL on this pair")
            continue
        key = f"{symbol}|{decision['direction']}|{h1['bar_time']}"
        signal_key = ("FINAL|" if decision["status"] == "FINAL_SIGNAL" else "PRE|") + key
        if signal_key not in state.get("sent", []):
            state.setdefault("sent", []).append(signal_key)
            levels = decision["levels"]
            side = "BUY" if decision["direction"] == "LONG" else "SELL"
            heading = "📣 ТОРГОВЫЙ СИГНАЛ" if decision["status"] == "FINAL_SIGNAL" else "👀 ПРЕДВАРИТЕЛЬНОЕ НАБЛЮДЕНИЕ"
            strategy = {
                "TREND_FOLLOWING": "TREND FOLLOWING",
                "PULLBACK_CONTINUATION": "PULLBACK CONTINUATION",
                "VOLATILITY_BREAKOUT": "VOLATILITY BREAKOUT",
                "LIQUIDITY_SWEEP_RECLAIM": "LIQUIDITY SWEEP & RECLAIM",
                "SESSION_BREAKOUT": "SESSION BREAKOUT",
                "RANGE_TRADING": "RANGE TRADING",
            }.get(decision.get("setup_type"), str(decision.get("setup_type")))
            structure = decision["structure"]
            h4s, h1s = structure["H4"], structure["H1"]
            freshness = signal_freshness_line(h1["bar_time"], 60)
            execution = execution_reference(symbol, levels["entry_reference"], levels["stop_loss"], decision["direction"])
            sizing = calculate_rub_risk(
                symbol, levels["entry_reference"], levels["stop_loss"], decision["direction"],
                ACCOUNT_BALANCE_RUB, levels.get("risk_pct_reference", RISK_PER_TRADE_PCT),
                slippage_pips=DEFAULT_SLIPPAGE_PIPS,
            )
            if sizing and sizing.get("status") == "OK":
                sizing_line = (
                    f"Депозит для расчёта: {ACCOUNT_BALANCE_RUB:,.0f} ₽ · лимит риска: {sizing['risk_budget_rub']:.0f} ₽\n"
                    f"Расчётный объём: {sizing['recommended_lots']:.2f} лота · риск с издержками: "
                    f"≈{sizing['estimated_risk_rub']:.0f} ₽\n"
                    f"На 1.00 лот: SL {sizing['stop_loss_per_lot_rub']:.0f} ₽ + спред "
                    f"{sizing['spread_per_lot_rub']:.0f} ₽ + буфер проскальзывания "
                    f"{sizing['slippage_buffer_per_lot_rub']:.0f} ₽\n"
                    f"Курс {sizing['quote_currency']}/RUB: {sizing['quote_to_rub']:.4f} (внешний дневной ориентир)"
                )
            elif sizing:
                sizing_line = f"⚠️ Лот в RUB не рассчитан: {sizing.get('reason', sizing['status'])}. Не угадывай объём."
            else:
                sizing_line = "⚠️ Риск в RUB не рассчитан. Не угадывай объём."
            entry_deviation_pips = (levels["max_entry_deviation"] / (0.01 if symbol.endswith("/JPY") else 0.0001))
            macro_bias = decision.get("macro_bias", {})
            macro_line = f"Макро: {macro_bias.get('direction') or 'NEUTRAL'} · база {macro_bias.get('base', 'NEUTRAL')} / котировка {macro_bias.get('quote', 'NEUTRAL')}"
            spread_line = (
                f"Справочный спред Альфа-Форекс: {execution['spread_reference_pips']:.1f} пипса (НЕ live) · "
                f"Entry: {execution['entry_side']} · SL trigger: {execution['stop_trigger_side']}"
                if execution else "Справочный спред недоступен; проверь Bid/Ask в MT5"
            )
            msg = (
                f"{heading}\n{symbol} · {side}\nСтратегия: {strategy}\n"
                f"Entry-ориентир: {fmt_price(levels['entry_reference'])}\n"
                f"Stop Loss: {fmt_price(levels['stop_loss'])}\n"
                f"Take Profit: {fmt_price(levels['take_profit'])}\n"
                f"R:R gross 1:{levels['rr_target']:.2f} · net estimate 1:{levels['net_rr_estimate']:.2f} · "
                f"риск до {levels.get('risk_pct_reference', RISK_PER_TRADE_PCT):.1f}%\n"
                f"Score: {decision['quality_score']}/100 · Confluence: +{decision.get('confluence_bonus', 0)} "
                f"({decision.get('confluence_hits', 0)}/{decision.get('confluence_total', 6)})\n{macro_line}\n"
                f"{spread_line}\n{ sizing_line }\n"
                f"Допустимое отклонение от Entry: не более {entry_deviation_pips:.1f} пипса. "
                "Если цена ушла дальше — НЕ входить по рынку. Если внутри диапазона, пересчитать риск от фактической цены.\n"
                f"Стоп: H4 структура + буфер ATR/спред · TP: D1/H4 структура\n"
                f"Структура H4: {h4s.get('break_type') or '—'} · H1: {h1s.get('break_type') or '—'}\n"
                f"Ретест H1: {'да' if h1s.get('retest_confirmed') else 'нет'}\n{freshness}\n"
                "ВАЖНО: расчётный спред и RUB-конвертация — внешние ориентиры, не котировки MT5. "
                "Перед обычным рыночным ордером на телефоне проверь Bid/Ask; BUY открывается по Ask, SELL по Bid. "
                "Стоп может исполниться хуже цены SL при гэпе/проскальзывании. Не расширяй SL после входа.\n"
                f"{SYMBOL_NUMBERS[symbol]}"
            )
            messages.append(msg)
        add_alert(journal, decision)

    save_journal(journal)
    state["sent"] = state.get("sent", [])[-1000:]
    save_state(state)
    stats = journal_summary(journal)
    wr = "н/д" if stats["win_rate_pct"] is None else f"{stats['win_rate_pct']:.1f}%"
    final_count = sum(d["status"] == "FINAL_SIGNAL" for d in decisions)
    status_counts, reason_counts = {}, {}
    for decision in decisions:
        status = decision.get("status", "UNKNOWN")
        status_counts[status] = status_counts.get(status, 0) + 1
        if status not in eligible:
            reason = decision.get("reason", status)
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
    setup_counts = {kind: sum(d.get("setup_type") == kind and d["status"] in eligible for d in decisions)
                    for kind in ("TREND_FOLLOWING", "PULLBACK_CONTINUATION", "LIQUIDITY_SWEEP_RECLAIM", "VOLATILITY_BREAKOUT", "SESSION_BREAKOUT", "RANGE_TRADING")}
    digest = (
        f"Скан {now}\nПар: {len(SYMBOLS)} | финальных условий: {final_count} | "
        + " | ".join(f"{k}: {v}" for k, v in setup_counts.items())
        + f"\nНовых уведомлений: {len(messages)} | статусы: "
        + " | ".join(f"{k}: {v}" for k, v in sorted(status_counts.items())) + "\n"
        f"Корреляция: {correlation.get('status')} | исключено пар: {len(correlation.get('filtered', []))}\n"
        f"Журнал: {stats['total_alerts']} | открыто: {stats['open']} | TP: {stats['wins']} | SL: {stats['losses']} | WR: {wr}\n"
        f"Обратный shadow-тест: TP {stats.get('inverse_wins', 0)} | SL {stats.get('inverse_losses', 0)} | "
        f"закрыто {stats.get('inverse_closed', 0)} | net {stats.get('inverse_net_r', 0):.2f}R (не реальные сделки)\n"
        f"Расчёт риска: RUB, депозит-ориентир {ACCOUNT_BALANCE_RUB:.0f} ₽, риск {RISK_PER_TRADE_PCT:.1f}%."
    )
    if reason_counts:
        digest += "\n\nПричины отказов (все пары):\n" + "\n".join(
            f"• {reason}: {count}" for reason, count in sorted(reason_counts.items(), key=lambda item: (-item[1], item[0]))
        )
    if diagnostics:
        digest += "\n\nПодробная диагностика:\n" + "\n".join(diagnostics)
    digest += "\n\n" + calendar_agent.upcoming_summary(calendar)
    headlines = news.get("items", [])[:6]
    if headlines:
        digest += "\n\nНовости (приоритетные):\n" + "\n".join(
            f"• [{x['impact']}/{x.get('stance', 'NEUTRAL')}] {x['title']} ({x['source']})" for x in headlines)
    digest += (
        f"\n\nRSS: HIGH {news.get('high_impact_count', 0)} | MEDIUM {news.get('medium_impact_count', 0)}"
        f" | directional {news.get('directional_count', 0)} | ошибок {len(news.get('errors', []))}"
        f"\nПокрытие новостей: {news.get('coverage_count', 0)}/8 валют "
        f"(минимум {news.get('coverage_required', 6)}; USD обязателен) — "
        f"{'OK' if news.get('coverage_ok') else 'НЕДОСТАТОЧНО'}"
        f"\nПокрыты: {', '.join(news.get('covered_currencies', [])) or 'нет'}; "
        f"нет покрытия: {', '.join(news.get('missing_currencies', [])) or 'нет'}"
        f"\nМакро-уклон: {macro.get('conclusion')}\nМетод: {macro.get('method')}"
    )
    if calendar.get("ready"):
        digest += f"\nКалендарь: {calendar.get('provider', 'unknown')}."
        if calendar.get("coverage_warning"):
            digest += f"\n⚠️ {calendar['coverage_warning']}"
        if calendar.get("errors"):
            digest += "\nПервичный источник недоступен: " + "; ".join(calendar["errors"][:1])
    else:
        digest += "\nКалендарь недоступен: новые финальные сигналы заблокированы."
    digest += "\nВремя событий UTC. Новости не заменяют экономический календарь."    # Telegram receives only actionable signal messages, or one concise
    # no-entry notice. Full diagnostics remain in the GitHub Actions log.
    if messages:
        for msg in messages:
            send_telegram(msg[:3900])
            print("Telegram signal delivered with freshness line:",
                  next((x for x in msg.splitlines() if x.startswith("Актуальность:")), "MISSING"))
    else:
        no_entry = "Точек входа не найдено."
        send_telegram(no_entry)
        print(no_entry)
    print(digest)


if __name__ == "__main__":
    main()
