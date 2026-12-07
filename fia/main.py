from datetime import datetime, timezone
from .config import SYMBOLS, SYMBOL_NUMBERS, RISK_PER_TRADE_PCT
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
from .signal_freshness import signal_freshness_line
from .execution_costs import execution_reference

def fmt_price(value):
    return "n/a" if value is None else (f"{value:.5f}" if abs(value)<100 else f"{value:.2f}")

def main():
    market_agent,technical_agent=MarketAgent(),TechnicalAgent()
    structure_agent=StructureAgent()
    news_agent,macro_agent=NewsAgent(),MacroContextAgent()
    calendar_agent,correlation_agent=EconomicCalendarAgent(),CorrelationAgent()
    risk_agent,chief=RiskAgent(),ChiefAnalyst()
    state,journal=load_state(),load_journal()

    news=news_agent.analyze()
    calendar=calendar_agent.analyze()
    macro=macro_agent.analyze(news,calendar)
    symbol_results,decisions,diagnostics={},{},[]
    for symbol,ticker in SYMBOLS.items():
        event_risk=calendar_agent.risk_for_symbol(symbol,calendar)
        frames,market_errors=market_agent.fetch(ticker)
        technical,technical_errors=technical_agent.analyze(frames) if frames else ({},{})
        structure,structure_errors=structure_agent.analyze(frames) if frames else ({},{})
        symbol_results[symbol]={"technical":technical,"frames":frames,"structure":structure}
        decision=chief.decide(symbol,technical,news,macro,None,risk_agent,event_risk,structure=structure,frames=frames)
        decisions[symbol]=decision
        if market_errors or technical_errors or structure_errors or decision["status"] not in ("TECHNICAL_PREALERT","FINAL_SIGNAL"):
            details="; ".join(market_errors+list(technical_errors.values())+list(structure_errors.values()))
            diagnostics.append(f"• {symbol}: {decision['status']} — {decision.get('reason',details or 'No confirmed setup')}")

    decision_list=list(decisions.values())
    correlation=correlation_agent.analyze(symbol_results,decision_list)
    if correlation.get("status")=="OK":
        diagnostics.extend(f"• {s}: CORRELATION_BLOCK — overlapping exposure" for s in correlation.get("filtered",[]))
    else:
        diagnostics.append(f"• Correlation filter: {correlation.get('status')} — {correlation.get('note','insufficient synchronized history')}")
    day_decisions=run_day_agent(SYMBOLS,{s:v["technical"] for s,v in symbol_results.items()},calendar_agent,calendar,news)

    frames_by_symbol={s:v["frames"] for s,v in symbol_results.items()}
    journal=update_outcomes(journal,frames_by_symbol)
    now=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    messages=[]
    eligible={"TECHNICAL_PREALERT","FINAL_SIGNAL"}
    for decision in decision_list:
        if decision["status"] not in eligible: continue
        symbol,h1=decision["symbol"],decision["h1"]
        key=f"{symbol}|{decision['direction']}|{h1['bar_time']}"
        signal_key=("FINAL|" if decision["status"]=="FINAL_SIGNAL" else "PRE|")+key
        if signal_key not in state.get("sent",[]):
            state.setdefault("sent",[]).append(signal_key)
            levels=decision["levels"]
            side="BUY" if decision["direction"]=="LONG" else "SELL"
            heading="📣 ТОРГОВЫЙ СИГНАЛ" if decision["status"]=="FINAL_SIGNAL" else "👀 ПРЕДВАРИТЕЛЬНОЕ НАБЛЮДЕНИЕ"
            strategy={"TREND_FOLLOWING":"TREND FOLLOWING","PULLBACK_CONTINUATION":"PULLBACK CONTINUATION — ЭКСПЕРИМЕНТ","VOLATILITY_BREAKOUT":"VOLATILITY BREAKOUT — ЭКСПЕРИМЕНТ","SESSION_BREAKOUT":"SESSION BREAKOUT — ЭКСПЕРИМЕНТ","RANGE_TRADING":"RANGE TRADING — ЭКСПЕРИМЕНТ"}[decision["setup_type"]]
            signal_risk_pct=levels.get("risk_pct_reference",RISK_PER_TRADE_PCT)
            structure=decision["structure"]
            h4s,h1s=structure["H4"],structure["H1"]
            freshness=signal_freshness_line(h1["bar_time"],60)
            execution=execution_reference(symbol,levels["entry_reference"],levels["stop_loss"],decision["direction"])
            mb=decision.get("macro_bias",{})
            macro_line=f"Макро: {mb.get('direction') or 'NEUTRAL'} · база {mb.get('base','NEUTRAL')} / котировка {mb.get('quote','NEUTRAL')}"
            msg=(f"{heading}\n{symbol} · {side}\nСтратегия: {strategy}\n"
                 f"Entry: {fmt_price(levels['entry_reference'])}\nStop Loss: {fmt_price(levels['stop_loss'])}\n"
                 f"Take Profit: {fmt_price(levels['take_profit'])}\nR:R 1:{levels['rr_target']:.2f} · риск до {signal_risk_pct:.1f}%\n"
                 f"Score: {decision['quality_score']}/100 · Confluence: +{decision.get('confluence_bonus',0)} ({decision.get('confluence_hits',0)}/{decision.get('confluence_total',6)})\n{macro_line}\n"
                  + (f"Альфа-Форекс: справочный спред {execution['spread_reference_pips']:.1f} пипса (не live)\n"
                    f"Спред / SL: {execution['spread_to_sl_pct']:.1f}% · оценка ширины спреда на 0.01 лота: {execution['spread_width_cost_quote']:.4f} {execution['quote_currency']}\n"
                    f"Движение Entry→SL на 0.01 лота: {execution['entry_to_sl_movement_quote']:.4f} {execution['quote_currency']} (без конвертации/комиссии/проскальзывания)\n"
                    f"SL проверяется по {execution['stop_trigger_side']}\n" if execution else
                    "Альфа-Форекс: справочный спред недоступен; проверь Bid/Ask в MT5\n")
                 + f"Структура H4: {h4s.get('break_type') or '—'} · H1: {h1s.get('break_type') or '—'}\n"
                 f"Ретест H1: {'да' if h1s.get('retest_confirmed') else 'нет'}\n{freshness}\n"
                 "Котировка внешнего источника, не MT5. Справочный спред не является текущим Bid/Ask; перед входом проверь обе цены в MT5. Объём рассчитай так, "
                 "чтобы риск по SL не превышал указанный лимит. Исполнение вручную.\n"
                 f"{SYMBOL_NUMBERS[symbol]}")
            messages.append(msg)
        add_alert(journal,decision)
    save_journal(journal)
    state["sent"]=state.get("sent",[])[-1000:]
    save_state(state)
    stats=journal_summary(journal)
    wr="н/д" if stats["win_rate_pct"] is None else f"{stats['win_rate_pct']:.1f}%"
    pullback_stats=journal_summary(journal,"PULLBACK_CONTINUATION")
    pullback_wr="н/д" if pullback_stats["win_rate_pct"] is None else f"{pullback_stats['win_rate_pct']:.1f}%"
    blocked=sum(d["status"] in ("EVENT_RISK_BLOCK","MACRO_NEWS_BLOCK","DIRECTIONAL_CONFLICT","CORRELATION_BLOCK") for d in decision_list)
    final_count=sum(d["status"]=="FINAL_SIGNAL" for d in decision_list)
    trend_count=sum(d.get("setup_type")=="TREND_FOLLOWING" and d["status"] in eligible for d in decision_list)
    pullback_count=sum(d.get("setup_type")=="PULLBACK_CONTINUATION" and d["status"] in eligible for d in decision_list)
    volatility_count=sum(d.get("setup_type")=="VOLATILITY_BREAKOUT" and d["status"] in eligible for d in decision_list)
    session_count=sum(d.get("setup_type")=="SESSION_BREAKOUT" and d["status"] in eligible for d in decision_list)
    range_count=sum(d.get("setup_type")=="RANGE_TRADING" and d["status"] in eligible for d in decision_list)
    experimental_types=("PULLBACK_CONTINUATION","VOLATILITY_BREAKOUT","SESSION_BREAKOUT","RANGE_TRADING")
    experimental_lines=[]
    for strategy_type in experimental_types:
        st=journal_summary(journal,strategy_type)
        wr_text="н/д" if st["win_rate_pct"] is None else "{:.1f}%".format(st["win_rate_pct"])
        experimental_lines.append("{}: {} | open {} | TP {} | SL {} | WR {} | net R {:.2f}".format(strategy_type,st["total_alerts"],st["open"],st["wins"],st["losses"],wr_text,st["net_r"]))
    digest=(f"Скан {now}\nПар: {len(SYMBOLS)} | финальных условий: {final_count} | Trend: {trend_count} | Pullback: {pullback_count} | Volatility: {volatility_count} | Session: {session_count} | Range: {range_count}\n"
            f"Новых уведомлений: {len(messages)} | заблокировано фильтрами: {blocked}\n"
            f"Корреляция: {correlation.get('status')} | исключено пар: {len(correlation.get('filtered',[]))}\n"
            f"Журнал: {stats['total_alerts']} | открыто: {stats['open']} | TP: {stats['wins']} | SL: {stats['losses']} | WR: {wr}\nЭкспериментальные стратегии (гипотетический журнал):\n" + "\n".join(experimental_lines))
    if diagnostics: digest+="\n\nДиагностика:\n"+"\n".join(diagnostics[:10])
    digest+="\n\n"+calendar_agent.upcoming_summary(calendar)
    headlines=news.get("items",[])[:6]
    if headlines:
        digest+="\n\nНовости (приоритетные):\n"+"\n".join(f"• [{x['impact']}/{x.get('stance','NEUTRAL')}] {x['title']} ({x['source']})" for x in headlines)
    digest+=(f"\n\nRSS: HIGH {news.get('high_impact_count',0)} | MEDIUM {news.get('medium_impact_count',0)} | directional {news.get('directional_count',0)}"
             f" | ошибок {len(news.get('errors',[]))}\nМакро-уклон: {macro.get('conclusion')}\nМетод: {macro.get('method')}")
    if calendar.get("ready"):
        digest+=f"\nКалендарь: {calendar.get('provider','unknown')}."
        if calendar.get("coverage_warning"): digest+=f"\n⚠️ {calendar['coverage_warning']}"
        if calendar.get("errors"): digest+="\nПервичный источник недоступен: "+"; ".join(calendar["errors"][:1])
    else: digest+="\nКалендарь недоступен: новые финальные сигналы заблокированы."
    digest+="\nВремя событий UTC. Новости не заменяют экономический календарь."
    print(digest)
    send_telegram(digest[:3900])
    for msg in messages:
        send_telegram(msg[:3900])
        print("Telegram signal delivered with freshness line:",next((x for x in msg.splitlines() if x.startswith("Актуальность:")),"MISSING"))

if __name__=="__main__":
    main()
