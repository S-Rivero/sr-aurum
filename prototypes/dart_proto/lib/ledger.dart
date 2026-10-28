/// Libro contable con invariantes I1 e I2 asertadas tras cada evento.
library;

import 'money.dart';

class LedgerError implements Exception {
  final String message;
  const LedgerError(this.message);
  @override
  String toString() => 'LedgerError: $message';
}

final class PnlTotals {
  Amount depositsNet = Amount.zero;
  Amount realized = Amount.zero;
  Amount commissions = Amount.zero;
  Amount liquidationFees = Amount.zero;
  Amount fundingPaid = Amount.zero;

  /// Gracias a la sobrecarga de operadores en Dart, I2 se lee igual que en Python:
  Amount get leftSide =>
      depositsNet + realized - commissions - liquidationFees - fundingPaid;
}

final class Position {
  bool isOpen = false;
  int sideSign = 1;
  Amount qty = Amount.zero;
  Amount entryNotional = Amount.zero;
  Amount margin = Amount.zero;
  int roundTrip = 0;
}

final class Ledger {
  Amount cash = Amount.zero;
  final Position pos = Position();
  final PnlTotals totals = PnlTotals();
  int events = 0;

  void checkInvariants() {
    if (cash.isNegative) {
      throw LedgerError('I1 violada: saldo de caja negativo ($cash)');
    }
    if (pos.margin.isNegative) {
      throw LedgerError('I1 violada: margen negativo (${pos.margin})');
    }
    final Amount left = totals.leftSide;
    final Amount right = cash + pos.margin;
    if (left != right) {
      throw LedgerError('I2 violada: izquierda ($left) != derecha ($right)');
    }
  }

  void applyDeposit(Amount amount) {
    if (amount.isNegative || amount.isZero) {
      throw const LedgerError('Deposito no positivo');
    }
    cash += amount;
    totals.depositsNet += amount;
    events++;
    checkInvariants();
  }

  void applyOpen(int sideSign, Amount qty, Amount notional, Amount margin, Amount fee) {
    if (pos.isOpen) {
      throw const LedgerError('Posicion ya abierta');
    }
    if (cash < margin + fee) {
      throw const LedgerError('Caja insuficiente para margen + fee');
    }
    cash = cash - margin - fee;
    totals.commissions += fee;
    pos
      ..isOpen = true
      ..sideSign = sideSign
      ..qty = qty
      ..entryNotional = notional
      ..margin = margin
      ..roundTrip += 1;
    events++;
    checkInvariants();
  }

  void applyFunding(Amount fundingPaid) {
    if (!pos.isOpen) {
      throw const LedgerError('Funding sin posicion abierta');
    }
    cash -= fundingPaid;
    totals.fundingPaid += fundingPaid;
    events++;
    checkInvariants();
  }

  void applyClose(Amount exitNotional, Amount fee) {
    if (!pos.isOpen) {
      throw const LedgerError('Cierre sin posicion abierta');
    }
    final Amount pnl = pos.sideSign > 0
        ? exitNotional - pos.entryNotional
        : pos.entryNotional - exitNotional;

    cash = cash + pos.margin + pnl - fee;
    totals.realized += pnl;
    totals.commissions += fee;
    pos
      ..isOpen = false
      ..qty = Amount.zero
      ..entryNotional = Amount.zero
      ..margin = Amount.zero;
    events++;
    checkInvariants();
  }
}
