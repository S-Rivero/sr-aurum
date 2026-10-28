import 'dart:math';
import 'dart:typed_data';

import 'package:sr_aurum_proto/ledger.dart';
import 'package:sr_aurum_proto/money.dart';
import 'package:sr_aurum_proto/rules.dart';

/// En Dart no existe un equivalente estandar a Hypothesis en el SDK;
/// verificamos invariancia al truncamiento y fuzzing deterministico de invariantes contables.
void testTruncationInvariance() {
  final Random rng = Random(42);
  const int n = 300;
  final Float64List close1h = Float64List(n);
  double price = 2000.0;
  for (int i = 0; i < n; i++) {
    price += (rng.nextDouble() - 0.5) * 30.0;
    if (price < 100) price = 100;
    close1h[i] = price;
  }

  final Float64List fullEma = calcEma(close1h, 21);
  final Float64List fullRsi = calcRsi(close1h, 14);

  for (final int cut in [25, 50, 120, 210, 299]) {
    final Float64List subClose = Float64List.sublistView(close1h, 0, cut + 1);
    final Float64List subEma = calcEma(subClose, 21);
    final Float64List subRsi = calcRsi(subClose, 14);
    for (int i = 0; i <= cut; i++) {
      if (fullEma[i].isNaN != subEma[i].isNaN ||
          (!fullEma[i].isNaN && fullEma[i] != subEma[i])) {
        throw StateError('Look-ahead en EMA para cut=$cut, i=$i');
      }
      if (fullRsi[i].isNaN != subRsi[i].isNaN ||
          (!fullRsi[i].isNaN && fullRsi[i] != subRsi[i])) {
        throw StateError('Look-ahead en RSI para cut=$cut, i=$i');
      }
    }
  }
}

void testLedgerPropertyFuzz() {
  final Random rng = Random(99);
  for (int trial = 0; trial < 200; trial++) {
    final Ledger l = Ledger();
    l.applyDeposit(const Amount.fromScaled(10000 * kScale));
    final int steps = rng.nextInt(50);
    for (int s = 0; s < steps; s++) {
      final int v = rng.nextInt(500);
      final Amount notional = Amount.fromScaled((100 + v) * kScale);
      final Amount margin = Amount.fromScaled((20 + (v % 100)) * kScale);
      final Amount fee = Amount.ratio(
        notional,
        const Amount.fromScaled(100000),
        const Amount.fromScaled(kScale),
        Rule.feeUp,
      );
      if (!l.pos.isOpen) {
        if (l.cash >= margin + fee) {
          l.applyOpen(1, const Amount.fromScaled(kScale), notional, margin, fee);
        }
      } else {
        final Amount funding = Amount.fromScaled(rng.nextInt(1000) - 500);
        if (l.cash > funding) {
          l.applyFunding(funding);
        }
        final Amount exitNotional = notional + Amount.fromScaled(rng.nextInt(2000) - 1000);
        l.applyClose(exitNotional, fee);
      }
    }
    l.checkInvariants();
  }
}

void main() {
  testTruncationInvariance();
  testLedgerPropertyFuzz();
  print('PASS: testTruncationInvariance & testLedgerPropertyFuzz');
}
