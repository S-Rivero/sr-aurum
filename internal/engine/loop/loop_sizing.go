package loop

import (
	"sr-aurum/internal/engine/exits"
	"sr-aurum/internal/engine/rules"
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

type SizingMode uint8

const (
	SizingPctAvailable SizingMode = iota + 1
	SizingFixedUSDT
)

type LoopConfig struct {
	Symbol          domain.Symbol
	InitialCapital  domain.Amount
	Leverage        int64
	SizingMode      SizingMode
	SizingRate      domain.Rate
	FixedOrderUSDT  domain.Amount
	Instrument      venue.InstrumentSpec
	PessimisticMode bool
	SampleInterval  domain.Timeframe
	ActiveTFs       []domain.Timeframe
	EntrySide       domain.Side
	EntryRule       rules.Rule
	ExitRule        rules.Rule
	TrailCfg        exits.TrailAndRatchetConfig
	TPStages        []exits.TPStage
	DCALevels       []exits.DCALevel
}

func ComputeOrderMarginBudget(cfg LoopConfig, availableCash domain.Amount) domain.Amount {
	if availableCash <= 0 {
		return 0
	}
	var b domain.Amount
	switch cfg.SizingMode {
	case SizingPctAvailable:
		b = domain.AmountFromRaw(domain.MulDiv(availableCash.Raw(), cfg.SizingRate.Raw(), domain.Scale))
		if b > availableCash {
			b = availableCash
		}
	case SizingFixedUSDT:
		b = cfg.FixedOrderUSDT
		if b > availableCash {
			b = availableCash
		}
	default:
		b = 0
	}
	if b <= 0 {
		return 0
	}
	return b
}

func BuildMarketEntryPosition(cfg LoopConfig, marginBudget domain.Amount, nextOpenPrice domain.Price) (venue.Position, domain.Amount, domain.Amount) {
	if marginBudget <= 0 || nextOpenPrice <= 0 {
		return venue.Position{}, 0, 0
	}
	lev := cfg.Leverage
	if lev < 1 {
		lev = 1
	}
	side := cfg.EntrySide
	if !side.IsValid() {
		side = domain.SideLong
	}
	fillPrice := venue.ApplySlippageAndQuantize(nextOpenPrice, side == domain.SideLong, cfg.Instrument.SlippageBps, cfg.Instrument.TickSize)
	notional := domain.AmountFromRaw(marginBudget.Raw() * lev)
	qty := domain.QtyFromRaw(domain.MulDiv(notional.Raw(), domain.Scale, fillPrice.Raw())).QuantizeFloor(cfg.Instrument.LotSize)
	if qty <= 0 {
		return venue.Position{}, 0, 0
	}
	stopPrice := exits.ComputeInitialStopPrice(side, fillPrice, lev, cfg.TrailCfg.FixedStopCapitalPct, cfg.Instrument.TickSize)
	tpPrice := domain.Price(0)
	if len(cfg.TPStages) > 0 {
		tpPrice = exits.TargetPriceForStage(side, fillPrice, lev, cfg.TPStages[0].TargetCapitalROI, cfg.Instrument.TickSize)
	}
	liqPrice := venue.CalculateIsolatedLiqPrice(side, fillPrice, qty, marginBudget, venue.DefaultMaintMarginRate)
	netFee, grossFee := venue.CalculateFillFees(cfg.Instrument, fillPrice, qty, false)
	return venue.Position{
		IsOpen:       true,
		Side:         side,
		EntryPrice:   fillPrice,
		Qty:          qty,
		InitialQty:   qty,
		LockedMargin: marginBudget,
		Leverage:     lev,
		StopPrice:    stopPrice,
		TPPrice:      tpPrice,
		LiqPrice:     liqPrice,
	}, netFee, grossFee
}
