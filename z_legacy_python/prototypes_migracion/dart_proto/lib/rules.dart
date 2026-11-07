/// Indicadores y arbol de reglas MTF usando `sealed class` y `Float64List` de Dart 3.
library;

import 'dart:typed_data';

/// Replica `sr_aurum.rules._helpers._apply_ewm` (siembra con SMA salteando NaNs iniciales).
Float64List applyEwm(Float64List values, int period, {bool wilder = false}) {
  final int n = values.length;
  final Float64List out = Float64List(n);
  for (int i = 0; i < n; i++) {
    out[i] = double.nan;
  }
  if (period <= 0 || n < period) return out;

  int validCount = 0;
  int seedAt = -1;
  double sum = 0.0;
  for (int i = 0; i < n; i++) {
    final double v = values[i];
    if (!v.isNaN) {
      sum += v;
      validCount++;
      if (validCount == period) {
        seedAt = i;
        break;
      }
    }
  }
  if (seedAt == -1) return out;

  final double alpha = wilder ? (1.0 / period) : (2.0 / (period + 1));
  double prev = sum / period;
  out[seedAt] = prev;

  for (int i = seedAt + 1; i < n; i++) {
    final double v = values[i];
    if (v.isNaN) {
      out[i] = prev;
      continue;
    }
    prev = alpha * v + (1.0 - alpha) * prev;
    out[i] = prev;
  }
  return out;
}

/// Replica `sr_aurum.rules._ema._calc_ema`.
Float64List calcEma(Float64List close, int period) =>
    applyEwm(close, period, wilder: false);

/// Replica `sr_aurum.rules._rsi._calc_rsi`.
Float64List calcRsi(Float64List close, int period) {
  final int n = close.length;
  final Float64List out = Float64List(n);
  for (int i = 0; i < n; i++) {
    out[i] = double.nan;
  }
  if (n == 0) return out;

  final Float64List gain = Float64List(n);
  final Float64List loss = Float64List(n);
  gain[0] = double.nan;
  loss[0] = double.nan;

  for (int i = 1; i < n; i++) {
    final double d = close[i] - close[i - 1];
    if (d.isNaN) {
      gain[i] = double.nan;
      loss[i] = double.nan;
    } else if (d > 0) {
      gain[i] = d;
      loss[i] = 0.0;
    } else if (d < 0) {
      gain[i] = 0.0;
      loss[i] = -d;
    } else {
      gain[i] = 0.0;
      loss[i] = 0.0;
    }
  }

  final Float64List avgGain = applyEwm(gain, period, wilder: true);
  final Float64List avgLoss = applyEwm(loss, period, wilder: true);

  for (int i = 0; i < n; i++) {
    final double ag = avgGain[i];
    final double al = avgLoss[i];
    if (ag.isNaN || al.isNaN) continue;
    if (al > 0) {
      final double rs = ag / al;
      out[i] = 100.0 - (100.0 / (1.0 + rs));
    } else if (al == 0 && ag > 0) {
      out[i] = 100.0;
    }
  }
  return out;
}

/// Replica `sr_aurum.rules._helpers.cross_above`.
Uint8List crossAbove(Float64List s1, Float64List s2) {
  final int n = s1.length;
  final Uint8List out = Uint8List(n);
  for (int i = 1; i < n; i++) {
    if ((s1[i] > s2[i]) && !(s1[i - 1] > s2[i - 1])) {
      out[i] = 1;
    }
  }
  return out;
}

/// Replica `sr_aurum.rules._helpers.is_below`.
Uint8List isBelow(Float64List s, double threshold) {
  final int n = s.length;
  final Uint8List out = Uint8List(n);
  for (int i = 0; i < n; i++) {
    if (s[i] < threshold) {
      out[i] = 1;
    }
  }
  return out;
}

/// Replica `sr_aurum.rules.rule_classes._align_to_base`:
/// La vela superior etiquetada L cierra en L + tfDurMs y recien se ve en baseIndex >= L + tfDurMs.
Uint8List alignToBase(
  Uint8List series,
  Int64List htfIndexMs,
  Int64List baseIndexMs,
  int tfDurMs,
) {
  final int n = baseIndexMs.length;
  final Uint8List out = Uint8List(n);
  if (series.isEmpty || n == 0) return out;

  int j = -1;
  for (int i = 0; i < n; i++) {
    final int tBase = baseIndexMs[i];
    while (j + 1 < htfIndexMs.length && (htfIndexMs[j + 1] + tfDurMs) <= tBase) {
      j++;
    }
    if (j >= 0) {
      out[i] = series[j];
    }
  }
  return out;
}

final class Frame {
  final Int64List indexMs;
  final int tfDurMs;
  final Float64List close;
  final Map<String, Float64List> indicators = {};

  Frame({
    required this.indexMs,
    required this.tfDurMs,
    required this.close,
  });
}

/// En Dart 3 podemos modelar el arbol de reglas como `sealed class` y evaluarlo con pattern matching exhaustivo.
sealed class RuleNode {
  const RuleNode();
}

final class AndRule extends RuleNode {
  final List<RuleNode> children;
  const AndRule(this.children);
}

final class OrRule extends RuleNode {
  final List<RuleNode> children;
  const OrRule(this.children);
}

final class RsiOversoldRule extends RuleNode {
  final String timeframe;
  final String col;
  final double threshold;
  const RsiOversoldRule({
    required this.timeframe,
    required this.col,
    required this.threshold,
  });
}

final class EmaCrossUpRule extends RuleNode {
  final String timeframe;
  final String colFast;
  final String colSlow;
  const EmaCrossUpRule({
    required this.timeframe,
    required this.colFast,
    required this.colSlow,
  });
}

Uint8List evaluateRule(RuleNode node, Map<String, Frame> dfs, String baseTf) {
  final Frame baseFrame = dfs[baseTf]!;
  final int n = baseFrame.indexMs.length;

  return switch (node) {
    AndRule(:final children) => () {
      if (children.isEmpty) return Uint8List(n);
      final Uint8List out = Uint8List.fromList(evaluateRule(children.first, dfs, baseTf));
      for (final child in children.skip(1)) {
        final Uint8List ev = evaluateRule(child, dfs, baseTf);
        for (int i = 0; i < n; i++) {
          out[i] = out[i] & ev[i];
        }
      }
      return out;
    }(),
    OrRule(:final children) => () {
      final Uint8List out = Uint8List(n);
      for (final child in children) {
        final Uint8List ev = evaluateRule(child, dfs, baseTf);
        for (int i = 0; i < n; i++) {
          out[i] = out[i] | ev[i];
        }
      }
      return out;
    }(),
    RsiOversoldRule(:final timeframe, :final col, :final threshold) => () {
      final Frame f = dfs[timeframe]!;
      final Uint8List raw = isBelow(f.indicators[col]!, threshold);
      return timeframe == baseTf
          ? raw
          : alignToBase(raw, f.indexMs, baseFrame.indexMs, f.tfDurMs);
    }(),
    EmaCrossUpRule(:final timeframe, :final colFast, :final colSlow) => () {
      final Frame f = dfs[timeframe]!;
      final Uint8List raw = crossAbove(f.indicators[colFast]!, f.indicators[colSlow]!);
      return timeframe == baseTf
          ? raw
          : alignToBase(raw, f.indexMs, baseFrame.indexMs, f.tfDurMs);
    }(),
  };
}
