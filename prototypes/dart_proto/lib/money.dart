/// Dinero exacto en escala 1e-8 (DM1) usando sobrecarga de operadores de Dart 3.
library;

const int kScale = 100000000;

class MoneyError implements Exception {
  final String message;
  const MoneyError(this.message);
  @override
  String toString() => 'MoneyError: $message';
}

enum RoundingMode { halfEven, down, up }

enum Rule {
  quoteCent(quantum: 1000000, mode: RoundingMode.halfEven), // 0.01
  satoshi(quantum: 1, mode: RoundingMode.halfEven),         // 1e-8
  feeUp(quantum: 1, mode: RoundingMode.up);                 // 1e-8 hacia arriba

  final int quantum;
  final RoundingMode mode;
  const Rule({required this.quantum, required this.mode});
}

/// En Dart 3 podemos usar sobrecarga de operadores (`+`, `-`, `<`, `>=`),
/// lo que permite escribir la invariante contable casi igual que en Python.
final class Amount implements Comparable<Amount> {
  final int scaled;

  const Amount.fromScaled(this.scaled);
  static const Amount zero = Amount.fromScaled(0);

  bool get isZero => scaled == 0;
  bool get isNegative => scaled < 0;

  Amount operator +(Amount other) => Amount.fromScaled(scaled + other.scaled);
  Amount operator -(Amount other) => Amount.fromScaled(scaled - other.scaled);
  Amount operator -() => Amount.fromScaled(-scaled);

  bool operator <(Amount other) => scaled < other.scaled;
  bool operator <=(Amount other) => scaled <= other.scaled;
  bool operator >(Amount other) => scaled > other.scaled;
  bool operator >=(Amount other) => scaled >= other.scaled;

  @override
  bool operator ==(Object other) => other is Amount && scaled == other.scaled;

  @override
  int get hashCode => scaled.hashCode;

  @override
  int compareTo(Amount other) => scaled.compareTo(other.scaled);

  /// Multiplicacion exacta con trap `MoneyError` si el producto no entra en 1e-8.
  Amount mulExact(Amount other) {
    final BigInt prod = BigInt.from(scaled) * BigInt.from(other.scaled);
    final BigInt scaleBig = BigInt.from(kScale);
    final BigInt quo = prod ~/ scaleBig;
    final BigInt rem = prod.remainder(scaleBig);
    if (rem != BigInt.zero) {
      throw MoneyError('Inexact: $scaled * ${other.scaled} deja resto $rem');
    }
    return Amount.fromScaled(quo.toInt());
  }

  /// Equivalente a `money.ratio`: `(num * factor) / den` redondeado en un solo paso segun `rule`.
  static Amount ratio(Amount num, Amount factor, Amount den, Rule rule) {
    if (den.scaled == 0) {
      throw const MoneyError('Division por cero en ratio');
    }
    BigInt n = BigInt.from(num.scaled) * BigInt.from(factor.scaled);
    BigInt d = BigInt.from(den.scaled) * BigInt.from(rule.quantum);
    if (d.isNegative) {
      n = -n;
      d = -d;
    }

    // Division piso en BigInt
    BigInt quo = n ~/ d;
    BigInt rem = n.remainder(d);
    if (rem.isNegative) {
      quo -= BigInt.one;
      rem += d;
    }

    switch (rule.mode) {
      case RoundingMode.down:
        break;
      case RoundingMode.up:
        if (rem > BigInt.zero) {
          quo += BigInt.one;
        }
      case RoundingMode.halfEven:
        final BigInt twiceRem = rem * BigInt.two;
        final int cmp = twiceRem.compareTo(d);
        if (cmp > 0 || (cmp == 0 && quo.isOdd)) {
          quo += BigInt.one;
        }
    }

    return Amount.fromScaled(quo.toInt() * rule.quantum);
  }

  @override
  String toString() {
    final String sign = scaled < 0 ? '-' : '';
    final int v = scaled.abs();
    final int whole = v ~/ kScale;
    final int frac = v % kScale;
    return '$sign$whole.${frac.toString().padLeft(8, '0')}';
  }
}
