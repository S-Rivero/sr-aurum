import 'dart:convert';
import 'dart:typed_data';

import 'package:sr_aurum_proto/ledger.dart';
import 'package:sr_aurum_proto/money.dart';
import 'package:sr_aurum_proto/rules.dart';

(Frame, Frame) generateDataset(int n1h) {
  final Int64List idx1h = Int64List(n1h);
  final Float64List close1h = Float64List(n1h);

  final int n4h = n1h ~/ 4;
  final Int64List idx4h = Int64List(n4h);
  final Float64List close4h = Float64List(n4h);

  double price = 30000.0;
  for (int i = 0; i < n1h; i++) {
    final int stepInt = (i * 1103515245 + 12345) & 0x7fffffff;
    final double step = (stepInt / 0x7fffffff) - 0.4995;
    price = price * (1.0 + step * 0.004);
    idx1h[i] = i * 3600000;
    close1h[i] = price;
    if (i % 4 == 3) {
      final int j = i ~/ 4;
      idx4h[j] = j * 4 * 3600000;
      close4h[j] = price;
    }
  }

  return (
    Frame(indexMs: idx1h, tfDurMs: 3600000, close: close1h),
    Frame(indexMs: idx4h, tfDurMs: 4 * 3600000, close: close4h),
  );
}

void main() {
  const int n1h = 100000;
  final (f1h, f4h) = generateDataset(n1h);

  // 1. Benchmark de indicadores + arbol de reglas MTF
  final Stopwatch swSignals = Stopwatch()..start();
  f1h.indicators['rsi_14'] = calcRsi(f1h.close, 14);
  f1h.indicators['ema_21'] = calcEma(f1h.close, 21);
  f4h.indicators['ema_9'] = calcEma(f4h.close, 9);
  f4h.indicators['ema_21'] = calcEma(f4h.close, 21);

  final Map<String, Frame> dfs = {'1h': f1h, '4h': f4h};
  const RuleNode tree = AndRule([
    RsiOversoldRule(timeframe: '1h', col: 'rsi_14', threshold: 45.0),
    EmaCrossUpRule(timeframe: '4h', colFast: 'ema_9', colSlow: 'ema_21'),
  ]);
  final Uint8List signals = evaluateRule(tree, dfs, '1h');
  swSignals.stop();

  int sigCount = 0;
  for (int i = 0; i < signals.length; i++) {
    sigCount += signals[i];
  }

  // 2. Benchmark del bucle contable (Ledger + Money exacto + invariantes I1/I2)
  final Stopwatch swLedger = Stopwatch()..start();
  final Ledger ledger = Ledger();
  ledger.applyDeposit(const Amount.fromScaled(100000 * kScale));

  const Amount feeRate = Amount.fromScaled(100000); // 0.001
  const Amount tenPct = Amount.fromScaled(10000000); // 0.10
  const Amount one = Amount.fromScaled(kScale);
  const Amount fundingStep = Amount.fromScaled(1000);

  for (int i = 0; i < n1h - 1; i++) {
    final bool trigger = (signals[i] == 1) || (i > 400 && i % 25 == 0);
    if (!ledger.pos.isOpen && trigger) {
      final int scaledNotional = (f1h.close[i + 1] * 100).toInt() * (kScale ~/ 100);
      final Amount notional = Amount.fromScaled(scaledNotional);
      final Amount margin = Amount.ratio(notional, tenPct, one, Rule.quoteCent);
      final Amount fee = Amount.ratio(notional, feeRate, one, Rule.feeUp);
      if (ledger.cash >= margin + fee) {
        ledger.applyOpen(1, one, notional, margin, fee);
      }
    } else if (ledger.pos.isOpen) {
      if (i % 8 == 0) {
        ledger.applyFunding(fundingStep);
      }
      if (i % 10 == 0) {
        final int scaledExit = (f1h.close[i + 1] * 100).toInt() * (kScale ~/ 100);
        final Amount exitNotional = Amount.fromScaled(scaledExit);
        final Amount fee = Amount.ratio(exitNotional, feeRate, one, Rule.feeUp);
        ledger.applyClose(exitNotional, fee);
      }
    }
  }
  swLedger.stop();

  final double signalsMs = swSignals.elapsedMicroseconds / 1000.0;
  final double ledgerMs = swLedger.elapsedMicroseconds / 1000.0;

  final Map<String, Object> report = {
    'language': 'Dart 3',
    'candles_1h': n1h,
    'candles_4h': f4h.close.length,
    'signals_count': sigCount,
    'ledger_events': ledger.events,
    'signals_ms': signalsMs,
    'ledger_ms': ledgerMs,
    'total_ms': double.parse((signalsMs + ledgerMs).toStringAsFixed(3)),
    'final_cash': ledger.cash.toString(),
    'first_ema21_at_20': f1h.indicators['ema_21']![20],
    'first_rsi14_at_14': f1h.indicators['rsi_14']![14],
  };

  print(const JsonEncoder.withIndent('  ').convert(report));
}
