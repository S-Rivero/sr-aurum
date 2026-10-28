package main

import (
	"errors"
	"fmt"
)

var ErrLedgerInvariant = errors.New("ledger: violacion de invariante contable")
var ErrInvalidEvent = errors.New("ledger: evento rechazado por el libro")

// PnlTotals replica `sr_aurum.ledger.book.PnlTotals`.
type PnlTotals struct {
	DepositsNet     Amount
	Realized        Amount
	Commissions     Amount
	LiquidationFees Amount
	FundingPaid     Amount
}

// LeftSide calcula el lado izquierdo de I2:
// capital_inicial (deposits_net) + PnL_realizado - comisiones - cargos_liq - funding_pagado.
func (p PnlTotals) LeftSide() Amount {
	return p.DepositsNet.
		Add(p.Realized).
		Sub(p.Commissions).
		Sub(p.LiquidationFees).
		Sub(p.FundingPaid)
}

type Position struct {
	IsOpen        bool
	SideSign      int64 // +1 largo, -1 corto
	Qty           Amount
	EntryNotional Amount
	Margin        Amount
	RoundTrip     int
}

// Ledger replica el bucle de `sr_aurum.ledger.book.Ledger`:
// cada evento muta el estado y asierta inmediatamente las invariantes I1..I4.
type Ledger struct {
	Cash     Amount
	Pos      Position
	Totals   PnlTotals
	Events   int
}

func NewLedger() *Ledger {
	return &Ledger{}
}

// CheckInvariants verifica I1 (no negativos) e I2 (identidad contable exacta).
func (l *Ledger) CheckInvariants() error {
	if l.Cash.IsNegative() {
		return fmt.Errorf("%w: I1 saldo de caja negativo (%s)", ErrLedgerInvariant, l.Cash)
	}
	if l.Pos.Margin.IsNegative() {
		return fmt.Errorf("%w: I1 margen negativo (%s)", ErrLedgerInvariant, l.Pos.Margin)
	}
	left := l.Totals.LeftSide()
	right := l.Cash.Add(l.Pos.Margin)
	if !left.Equal(right) {
		return fmt.Errorf("%w: I2 izquierda (%s) != derecha (%s)", ErrLedgerInvariant, left, right)
	}
	return nil
}

func (l *Ledger) ApplyDeposit(amount Amount) error {
	if amount.IsNegative() || amount.IsZero() {
		return fmt.Errorf("%w: deposito no positivo", ErrInvalidEvent)
	}
	l.Cash = l.Cash.Add(amount)
	l.Totals.DepositsNet = l.Totals.DepositsNet.Add(amount)
	l.Events++
	return l.CheckInvariants()
}

func (l *Ledger) ApplyOpen(sideSign int64, qty Amount, notional Amount, margin Amount, fee Amount) error {
	if l.Pos.IsOpen {
		return fmt.Errorf("%w: posicion ya abierta", ErrInvalidEvent)
	}
	totalNeeded := margin.Add(fee)
	if l.Cash.Cmp(totalNeeded) < 0 {
		return fmt.Errorf("%w: caja insuficiente para margen + fee", ErrInvalidEvent)
	}
	l.Cash = l.Cash.Sub(margin).Sub(fee)
	l.Totals.Commissions = l.Totals.Commissions.Add(fee)
	l.Pos = Position{
		IsOpen:        true,
		SideSign:      sideSign,
		Qty:           qty,
		EntryNotional: notional,
		Margin:        margin,
		RoundTrip:     l.Pos.RoundTrip + 1,
	}
	l.Events++
	return l.CheckInvariants()
}

func (l *Ledger) ApplyFunding(fundingPaid Amount) error {
	if !l.Pos.IsOpen {
		return fmt.Errorf("%w: funding sin posicion abierta", ErrInvalidEvent)
	}
	// Funding positivo = paga la posicion; se descuenta de caja
	l.Cash = l.Cash.Sub(fundingPaid)
	l.Totals.FundingPaid = l.Totals.FundingPaid.Add(fundingPaid)
	l.Events++
	return l.CheckInvariants()
}

func (l *Ledger) ApplyClose(exitNotional Amount, fee Amount) error {
	if !l.Pos.IsOpen {
		return fmt.Errorf("%w: cierre sin posicion abierta", ErrInvalidEvent)
	}
	var pnl Amount
	if l.Pos.SideSign > 0 {
		pnl = exitNotional.Sub(l.Pos.EntryNotional)
	} else {
		pnl = l.Pos.EntryNotional.Sub(exitNotional)
	}

	l.Cash = l.Cash.Add(l.Pos.Margin).Add(pnl).Sub(fee)
	l.Totals.Realized = l.Totals.Realized.Add(pnl)
	l.Totals.Commissions = l.Totals.Commissions.Add(fee)
	l.Pos = Position{
		IsOpen:    false,
		RoundTrip: l.Pos.RoundTrip,
	}
	l.Events++
	return l.CheckInvariants()
}
